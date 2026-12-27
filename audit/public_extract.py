"""Extract goal-state changes from four pinned public archives, without a simulator."""
import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfileobj
from urllib.request import urlopen

import h5py
import numpy as np

KITCHEN = "https://rail.eecs.berkeley.edu/datasets/offline_rl/kitchen/"
ROBO = ("https://huggingface.co/datasets/robomimic/robomimic_datasets/resolve/"
        "74fa018461f479cd9fd15b924a16103012096203/v1.5/can/paired/low_dim_v15.hdf5")
FILES = {
    "complete": (KITCHEN+"mini_kitchen_microwave_kettle_light_slider-v0.hdf5",
                 "cd797c38cd52dfbe3f960cef73935cc724847abd189e47a703a7a2315ed60a81"),
    "partial": (KITCHEN+"kitchen_microwave_kettle_light_slider-v0.hdf5",
                "57bfd9c5fe88a7cf702bbaf8b7cd800d30cd869e7f73416007238d26cd859800"),
    "mixed": (KITCHEN+"kitchen_microwave_kettle_bottomburner_light-v0.hdf5",
              "a30382a50278fdaea2e2d88e5f2836a95bcf9b581d252617872fd6537302721b"),
    "can": (ROBO, "5ad06c3591d929eadddc8a7511200a08a58686bfbb22691e966398f0fa005d66"),
}


def verify(path, expected):
    with path.open("rb") as stream:
        digest = sha256()
        for block in iter(lambda: stream.read(1024*1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError(f"wrong archive: {path}")


def download(folder):
    """Optional public download. Refuse to overwrite existing inputs."""
    folder.mkdir(exist_ok=True)
    for name, (url, expected) in FILES.items():
        dest = folder/f"{name}.hdf5"
        if dest.exists():
            verify(dest, expected)
            continue
        tmp = folder/f"{name}.part"
        with urlopen(url, timeout=120) as src, tmp.open("xb") as out:
            copyfileobj(src, out)
        verify(tmp, expected)
        tmp.rename(dest)


def changes(values):
    """Zero-based observation index and new hexadecimal goal mask."""
    points = np.r_[0, np.flatnonzero(values[1:] != values[:-1])+1]
    return "|".join(f"{i}:{values[i]:x}" for i in points)


def kitchen_mask(obs, name):
    # D4RL v0 official task order for complete/partial. The fourth bit changes for mixed.
    goals = [(22, [-.75]), (23, [-.23, .75, 1.62, .99, 0., 0., -.06]),
             (17, [-.69, -.05]), (11, [-.88, -.01]) if name == "mixed" else (19, [.37])]
    expected = np.zeros(30, dtype=np.float32)
    bits = np.zeros(len(obs), dtype=np.uint8)
    for i, (start, target) in enumerate(goals):
        part = slice(start, start+len(target))
        expected[part] = target
        delta = obs[:, part].astype(float) - target
        bits |= (np.linalg.norm(delta, axis=1) < .3).astype(np.uint8) << i
    if not np.all(obs[:, 30:] == expected):
        raise ValueError("unexpected kitchen target vector")
    return bits


def kitchen(f, name, ids, counts):
    obs, act = f["observations"][:], f["actions"][:]
    terminal, timeout = f["terminals"][:], f["timeouts"][:]
    masks = kitchen_mask(obs, name)
    total = np.array([int(m).bit_count() for m in masks])
    if not np.array_equal(total, f["rewards"][:]):
        raise ValueError("reward disagrees with same-row goal count")
    boundaries = terminal | timeout
    if not boundaries[-1] or (terminal & timeout).any():
        raise ValueError("ambiguous recording boundaries")
    mismatch = (total[1:] != total[:-1]) & ~boundaries[:-1]
    counts.append((name, len(obs), "obs", 0, int((~boundaries[:-1]).sum()), int(mismatch.sum())))
    start = 0
    for episode, end in enumerate(np.flatnonzero(boundaries)+1):
        h = sha256(obs[start:end, :30].astype("<f4").tobytes())
        h.update(act[start:end].astype("<f4").tobytes())
        key = h.hexdigest()
        if name == "partial":
            if key in ids:
                raise ValueError("duplicate in reference set")
            ids[key] = episode
        if key not in ids:
            raise ValueError("unmatched kitchen motion")
        yield (name, episode, "", start, end-start, "timeout" if timeout[end-1] else "terminal",
               ids[key], changes(masks[start:end]))
        start = end


def can_mask(xyz, eef):
    # robosuite v1.5.1 PickPlaceCan, bin index 3. Relative pose precedes world XYZ.
    inside = ((xyz > [.1, .28, .8]) & (xyz < [.1+.39/2, .28+.49/2, .8+.1])).all(axis=1)
    reach = 1 - np.tanh(10*np.linalg.norm(xyz-eef, axis=1))
    return (inside & (reach < .6)).astype(np.uint8)


def can(f, counts):
    data = f["data"]
    env = json.loads(data.attrs["env_args"])
    if (env["env_name"], env["env_version"]) != ("PickPlaceCan", "1.5.1"):
        raise ValueError("unsupported environment")
    train, valid = (set(f["mask"][k].asstr()[:]) for k in ("train", "valid"))
    if train & valid or train | valid != set(data):
        raise ValueError("invalid split")
    initial = defaultdict(list)
    total = mismatch = 0
    for i in range(len(data)):
        name = f"demo_{i}"
        d = data[name]
        xyz, old_xyz = (d[k+"/object"][:, 7:10] for k in ("next_obs", "obs"))
        tip, old_tip = (d[k+"/robot0_eef_pos"][:] for k in ("next_obs", "obs"))
        if not (np.array_equal(xyz[:-1], old_xyz[1:]) and np.array_equal(tip[:-1], old_tip[1:])):
            raise ValueError("broken observation sequence")
        masks = can_mask(xyz, tip)
        if not np.array_equal(masks, d["rewards"][:]):
            raise ValueError("reward disagrees with next_obs")
        mismatch += int((can_mask(old_xyz, old_tip) != masks).sum())
        total += len(masks)
        # Candidate match by exact initial end-effector position, then check the entire state.
        pair = initial[tuple(old_tip[0])]
        state = d["states"][0]
        if pair and not np.allclose(pair[0][1], state, atol=1e-12, rtol=0):
            raise ValueError("same end-effector position but different initial state")
        pair.append((i, state))
        yield ("can", i, "train" if name in train else "valid",
               0, len(masks), "end", pair[0][0], changes(masks))
    if not all(len(items) == 2 for items in initial.values()):
        raise ValueError("unpaired initial states")
    counts.append(("can", total, "next_obs", 0, total, mismatch))


def extract(folder, out):
    rows, counts, ids = [], [], {}
    for name in ("partial", "complete", "mixed", "can"):
        path = folder/f"{name}.hdf5"
        verify(path, FILES[name][1])
        with h5py.File(path, "r") as f:
            if name == "can":
                rows.extend(can(f, counts))
            else:
                rows.extend(kitchen(f, name, ids, counts))
    out.mkdir()
    with (out/"events.csv").open("x", encoding="utf8", newline="") as stream:
        w = csv.writer(stream, lineterminator="\n")
        w.writerow("source episode split start n boundary link changes".split())
        w.writerows(rows)
    with (out/"alignment.csv").open("x", encoding="utf8", newline="") as stream:
        w = csv.writer(stream, lineterminator="\n")
        w.writerow("source rows matched_field mismatches shifted_rows shifted_mismatches".split())
        w.writerows(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--download", action="store_true", help="fetch the pinned public HDF5 files")
    args = parser.parse_args()
    if args.download:
        download(args.folder)
    extract(args.folder, args.out)
