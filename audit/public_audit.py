"""Rescore derived D4RL Kitchen and robomimic Can events using the standard library."""
import argparse
from collections import Counter, defaultdict
import csv
from pathlib import Path

SIZES = {"complete": 19, "partial": 613, "mixed": 613, "can": 200}
WINDOW = 10


def sequence(row):
    """Decode changes at zero-based observation indices. No interpolation across segments."""
    n = int(row["n"])
    if not 0 < n <= 1000:
        raise ValueError("bad horizon")
    out = []
    previous = -1
    mask = None
    for change in row["changes"].split("|"):
        t, token = change.split(":")
        index, value = int(t), int(token, 16)
        if (not previous < index < n or value == mask or (mask is None and index != 0)
                or not 0 <= value <= (1 if row["source"] == "can" else 15)):
            raise ValueError("invalid change sequence")
        if mask is not None:
            out.extend([mask]*(index-previous))
        mask, previous = value, index
    out.extend([mask]*(n-previous))
    return out


def audit(bits, full):
    """Loss is leaving a previously reached goal region, regardless of the cause."""
    seen = lost = returned = 0
    handoffs = absent = prior_gap = follow_gap = follow_unknown = 0
    first_hit = first_loss = missed_at = None
    streak = longest = 0
    for i, current in enumerate(bits):
        if current & ~seen and seen:
            handoffs += 1
            if seen & ~current:
                absent += 1
                if missed_at is None:
                    missed_at = i
            prior_gap += int(bool(lost or seen & ~current))
            if i+WINDOW > len(bits):
                follow_unknown += 1
            else:
                follow_gap += int(any(seen & ~m for m in bits[i:i+WINDOW]))
        seen |= current
        missing = seen & ~current
        if missing and first_loss is None:
            first_loss = i
        lost |= missing
        returned |= current & lost
        streak = streak+1 if missing else 0
        longest = max(longest, streak)
        if first_hit is None and current == full:
            first_hit = i
    enough = first_hit is not None and len(bits)-first_hit >= WINDOW
    return dict(segments=1, multi=int(seen.bit_count() >= 2), ever=int(seen == full),
                simultaneous=int(first_hit is not None), final=int(bits[-1] == full),
                last10=int(len(bits) >= WINDOW and all(m == full for m in bits[-WINDOW:])),
                hit10=int(enough and all(m == full for m in bits[first_hit:first_hit+WINDOW])),
                hit_short=int(first_hit is not None and not enough),
                loss=int(bool(lost)), loss10=int(longest >= WINDOW), reentry=int(bool(returned)),
                missing_end=int(bool(seen & ~bits[-1])), handoffs=handoffs, absent=absent,
                prior_gap=prior_gap, follow_gap=follow_gap, follow_short=follow_unknown), (
                    first_hit, first_loss, missed_at, longest)


def read(path):
    groups = defaultdict(list)
    with path.open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            group = groups[row["source"]]
            if int(row["episode"]) != len(group):
                raise ValueError("missing, duplicated or reordered segment")
            can = row["source"] == "can"
            if can:
                if row["boundary"] != "end" or row["split"] not in {"train", "valid"}:
                    raise ValueError("bad can split")
            else:
                expected = int(group[-1]["start"])+int(group[-1]["n"]) if group else 0
                if int(row["start"]) != expected or row["boundary"] not in {"terminal", "timeout"}:
                    raise ValueError("bad kitchen boundary")
            sequence(row)
            group.append(row)
    if {k: len(v) for k, v in groups.items()} != SIZES:
        raise ValueError("unexpected archive coverage")
    return groups


def validate_links(groups):
    reference = groups["partial"]
    for source in ("partial", "complete", "mixed"):
        links = set()
        for row in groups[source]:
            idx = int(row["link"])
            if not 0 <= idx < len(reference) or idx in links:
                raise ValueError("invalid motion link")
            links.add(idx)
            ref = reference[idx]
            if row["n"] != ref["n"] or (source == "partial" and row["episode"] != row["link"]):
                raise ValueError("unpaired kitchen motion")
            # First three predicates are identical across Kitchen variants.
            mask = 7 if source == "mixed" else 15
            if any((a ^ b) & mask for a, b in zip(sequence(row), sequence(ref))):
                raise ValueError("inconsistent common predicates")
    pairs = defaultdict(list)
    for row in groups["can"]:
        pairs[row["link"]].append(row)
    if any(len(p) != 2 or p[0]["episode"] != k for k, p in pairs.items()):
        raise ValueError("unpaired Can initial state")
    return pairs


def summaries(groups):
    pairs = validate_links(groups)
    output, examples = [], []
    for source, rows in groups.items():
        full = 1 if source == "can" else 15
        cuts = ("train", "valid", "all") if source == "can" else ("both", "terminal_only")
        for cut in cuts:
            counts = Counter()
            bits = []
            for row in rows:
                if source == "can" and cut not in (row["split"], "all"):
                    continue
                bits.extend(sequence(row))
                if cut == "terminal_only" and row["boundary"] == "timeout":
                    continue
                stats, (hit, loss, absent, longest) = audit(bits, full)
                counts.update(stats)
                if cut == "both" and loss is not None:
                    examples.append((source, row["episode"], row["link"], loss, absent, longest,
                                     stats["missing_end"], row["changes"]))
                bits = []
            if bits:
                raise ValueError("unclosed segment")
            output.append([source, cut, *counts.values()])
    split_overlap = sum(p[0]["split"] != p[1]["split"] for p in pairs.values())
    opposite = sum(sequence(p[0])[-1] != sequence(p[1])[-1] for p in pairs.values())
    print(f"Can pairs {len(pairs)}, crossing train/valid {split_overlap}, opposite endings {opposite}")
    print(f"Kitchen motions shared with Partial: Complete {len(groups['complete'])}, Mixed {len(groups['mixed'])}")
    return [("summary.csv", ["source", "cut", *counts], output),
            ("losses.csv", "source episode link first_loss first_absent longest missing_end changes".split(),
             examples)]


def inspect(groups, source, episode):
    """Display this episode and other annotations or recordings linked to it."""
    if source not in groups or not 0 <= episode < len(groups[source]):
        raise ValueError("unknown episode")
    link = groups[source][episode]["link"]
    for name, rows in groups.items():
        if (name == "can") != (source == "can"):
            continue
        labels = (["can in bin and hand away"] if name == "can" else
                  ["microwave", "kettle", "light", "burner" if name == "mixed" else "slider"])
        for r in rows:
            if r["link"] != link:
                continue
            bits = sequence(r)
            print(name, r["episode"], r["split"], len(bits), "observations,", r["boundary"])
            previous = 0
            for t, mask in enumerate(bits):
                if mask != previous:
                    changed = [("+" if mask & (1 << j) else "-")+label
                               for j, label in enumerate(labels) if (previous ^ mask) & (1 << j)]
                    print(f"  {t:>3}", *changed)
                previous = mask
            stats, (hit, loss, absent, longest) = audit(bits, (1 << len(labels))-1)
            print("  first all", hit, "first loss", loss, "prior absent at", absent,
                  "longest gap", longest, "short follow-up", bool(stats["hit_short"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events", type=Path)
    parser.add_argument("out", type=Path, nargs="?")
    parser.add_argument("--episode", nargs=2, metavar=("SOURCE", "ID"))
    args = parser.parse_args()
    groups = read(args.events)
    if args.episode and args.out is None:
        validate_links(groups)
        return inspect(groups, args.episode[0], int(args.episode[1]))
    if args.out is None or args.episode:
        parser.error("supply either a new output folder or --episode SOURCE ID")
    tables = summaries(groups)
    args.out.mkdir()
    for filename, fields, rows in tables:
        with (args.out/filename).open("x", encoding="utf8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(fields)
            writer.writerows(rows)


if __name__ == "__main__":
    main()
