# ORBIT 回归检查

PR 的 verify 在 Python 3.12 安装 numpy==2.2.6 和 opencv-python-headless==4.11.0.86，运行 pip check、`python .github/check_tests.py fast` 和原有五张样图检查。快速集覆盖实例选择、任务规划、模拟传输及六场景摘要。向 main 提交时仍先检查来源。

推送到 dev/main 或手动触发工作流时另跑三个独立任务。PR 上显示 skipped 表示未执行。使用 Linux、Mesa EGL 和全新 Python 3.12 虚拟环境，在仓库根目录执行以下命令。

```bash
export MUJOCO_GL=egl LIBGL_ALWAYS_SOFTWARE=1
python -m pip install -r requirements-linux.txt
python -m pip check
python -VV
python -m pip freeze
time python .github/check_tests.py full
time python test_adapter.py
time python trial.py ci-trial
python .github/check_trial.py ci-trial/summary.json
```

完整发现包含物理单测。适配器只用本地模拟 HTTP。六场景中禁用重试和二次扰动应停止，其余四例应放置成功。每次使用新目录。Actions 日志保留环境、耗时和异常，失败时打印已生成的 summary.json。超时或依赖不可用时按未完成处理。无需模型密钥。

在临时检出中向 test_task_plan.py 末尾追加以下用例，再跑 fast 应退出 1。将 fail 改为 skipTest 应单列跳过且仍退出 1。

```python
class Regression(unittest.TestCase):
    def test_injected(self):
        self.fail("injected")
```
