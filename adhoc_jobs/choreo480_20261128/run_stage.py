import os, sys, subprocess, runpy, threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)
os.environ.update(PYTHONUTF8='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
target, *arguments = sys.argv[1:]
original_run = subprocess.run
lock = threading.Lock()

def recorded_run(*args, **kwargs):
    result = original_run(*args, **kwargs)
    cmd = args[0] if args else kwargs.get('args', [])
    if isinstance(cmd, (list, tuple)) and any('depthflow_' in str(x) for x in cmd):
        output = (result.stdout or '') + '\n' + (result.stderr or '')
        with lock:
            with Path(os.environ['CHOREO_CHILD_LOG']).open('a', encoding='utf-8') as handle:
                handle.write('\nCOMMAND: ' + repr(cmd) + '\n' + output + '\n')
        if any('depthflow_choreo_shot.py' in str(x) for x in cmd):
            for line in output.splitlines():
                if 'OpenGL Renderer' in line:
                    print(line, flush=True)
            if 'NVIDIA GeForce RTX 3050' not in output or 'Intel Iris' in output:
                raise RuntimeError('STOP: expected NVIDIA renderer not confirmed; inspect children.log')
    return result

subprocess.run = recorded_run
sys.argv = [target] + arguments
runpy.run_path(target, run_name='__main__')
