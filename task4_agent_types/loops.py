from mini_agent.agent import LOOPS, Agent
from mini_agent import checks
import copy
import json
import subprocess
import sys
import time


REFLEXION_HINT = 'Before fixing, write repro_check.py in the repository root: it must exit with code 1 while the bug is present and 0 once it is fixed. Run it with `python repro_check.py`. Do not put it in tests/.'


class ReActThought(Agent):
    name = 'react_thought'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        orig_schemas = self.tools.schemas
        orig_execute = self.tools.execute
        self.thought_stats = {'thought_calls': 0, 'missing_thought': 0, 'thought_chars': 0}

        def schemas():
            schemas = copy.deepcopy(orig_schemas())
            for s in schemas:
                s['function']['parameters']['properties']['thought'] = {'type': 'string', 'description': 'Your reasoning for this call: what you know and what you expect to see.'}
                s['function']['parameters'].setdefault('required', []).append('thought')
            return schemas

        self.tools.schemas = schemas

        def execute(name, arguments):
            try:
                args = json.loads(arguments) if arguments else {}
            except json.JSONDecodeError:
                return orig_execute(name, arguments)
            else:
                if not isinstance(args, dict):
                    return orig_execute(name, arguments)

            thought = args.pop('thought', None)
            if thought:
                self.thought_stats['thought_calls'] += 1
                self.thought_stats['thought_chars'] += len(thought)
            else:
                self.thought_stats['missing_thought'] += 1

            return orig_execute(name, json.dumps(args))

        self.tools.execute = execute

    def run(self, task):
        result = super().run(task)
        result.loop_stats = dict(self.thought_stats)
        return result


class Reflexion(ReActThought):
    name = 'reflexion'

    def __init__(self, *args, attempts=3, critique_chars=4000, **kwargs):
        super().__init__(*args, **kwargs)
        self.attempts = int(attempts)
        self.critique_chars = int(critique_chars)

    def evaluate(self, task, result):
        tests_stdout = ''
        repro_stdout = ''
        repro_stderr = ''
        tests_ok = False
        repro_exists = (self.tools.root / 'repro_check.py').is_file()
        repro_ok = False

        try:
            tests = subprocess.run(
                [sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '-m', 'not slow'],
                cwd=self.tools.root, capture_output=True, text=True, timeout=300,
            )
            tests_ok = tests.returncode == 0
            tests_stdout = tests.stdout or ''
        except subprocess.TimeoutExpired as exc:
            tests_stdout = exc.stdout or ''

        if repro_exists:
            try:
                repro = subprocess.run(
                    [sys.executable, 'repro_check.py'],
                    cwd=self.tools.root, capture_output=True, text=True, timeout=120,
                )
                repro_ok = repro.returncode == 0
                repro_stdout = repro.stdout or ''
                repro_stderr = repro.stderr or ''
            except subprocess.TimeoutExpired as exc:
                repro_stdout = exc.stdout or ''
                repro_stderr = exc.stderr or ''

        submitted = result.stop_reason == 'submitted'
        if repro_exists:
            passed = submitted and tests_ok and repro_ok
        else:
            passed = submitted and tests_ok and task.get('feedback') != 'issue-only'

        def as_text(value):
            return value.decode(errors='replace') if isinstance(value, bytes) else value

        output = as_text(tests_stdout)[-1000:] + (as_text(repro_stdout) + as_text(repro_stderr))[-500:]
        return {
            'tests_ok': tests_ok,
            'repro_exists': repro_exists,
            'repro_ok': repro_ok,
            'submitted': submitted,
            'passed': passed,
            'output': output,
        }

    def critique(self, task, result, ev):
        trajectory = []
        for m in self.messages:
            if m.kind == 'assistant' and m.tool_calls:
                for c in m.tool_calls:
                    name = c['function']['name']
                    try:
                        args = json.loads(c['function']['arguments'])
                    except Exception:
                        args = {}
                    if not isinstance(args, dict):
                        args = {}
                    thought = str(args.pop('thought', ''))[:200]
                    rest = json.dumps(args)[:200]
                    trajectory.append(f'step {m.step}: {name} | thought: {thought} | args: {rest}')

        prompt = (
            'Write a short critique of this failed attempt to fix a bug: what went wrong, the likely cause, and what to do differently next time. At most 8 lines.\n\nTask:\n'
            + task['prompt'][:1500]
            + '\n\nStop reason: '
            + result.stop_reason
            + '\n\nEvaluator (project tests and repro_check.py):\n'
            + ev['output'][-1500:]
            + '\n\nTrajectory:\n'
            + '\n'.join(trajectory)
        )
        prompt = prompt[:self.critique_chars]
        answer = self.llm.chat([{'role': 'user', 'content': prompt}], tag='reflection')
        return (answer.content or '').strip()[:1000]

    def run(self, task):
        started = time.time()
        total = self.max_steps
        per = max(1, total // self.attempts)
        snapshot = checks.snapshot_workspace(self.tools.root)
        critiques = []
        attempts_info = []
        steps = tool_calls = tool_errors = peak = 0
        solved = None
        for i in range(1, self.attempts + 1):
            if i > 1:
                checks.restore_workspace(self.tools.root, snapshot)
            self.max_steps = per
            prompt = task['prompt'] + '\n\n' + REFLEXION_HINT
            if critiques:
                prompt += '\n\nLessons from your earlier failed attempts:\n' + '\n---\n'.join(critiques)
            result = super().run({**task, 'prompt': prompt})
            steps += result.steps
            tool_calls += result.tool_calls
            tool_errors += result.tool_errors
            peak = max(peak, result.peak_context_tokens)
            ev = self.evaluate(task, result)
            attempts_info.append({
                'attempt': i,
                'steps': result.steps,
                'stop_reason': result.stop_reason,
                'submitted': ev['submitted'],
                'tests_ok': ev['tests_ok'],
                'repro_exists': ev['repro_exists'],
                'repro_ok': ev['repro_ok'],
                'passed': ev['passed'],
                'critique_chars': 0,
            })
            if ev['passed']:
                solved = i
                break
            if i < self.attempts:
                text = self.critique(task, result, ev)
                critiques.append(text)
                attempts_info[-1]['critique_chars'] = len(text)
        self.max_steps = total
        result.steps = steps
        result.tool_calls = tool_calls
        result.tool_errors = tool_errors
        result.peak_context_tokens = peak
        result.wall_clock_s = round(time.time() - started, 2)
        result.loop_stats = {
            **result.loop_stats,
            'attempts_used': len(attempts_info),
            'solved_on_attempt': solved,
            'attempts': attempts_info,
        }
        return result


LOOPS['react_thought'] = ReActThought
LOOPS['reflexion'] = Reflexion
