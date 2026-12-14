"""Verify that the default resource asks for a supplied workload image."""
import subprocess
import sys

image = sys.argv[1]
message = 'Supply a compatible gateway image using the hermes-image resource.\n'
for args in ([], ['--check'], ['--ready']):
    result = subprocess.run(
        ['docker', 'run', '--rm', '--network', 'none', image, *args],
        capture_output=True, text=True, check=False,
    )
    assert (result.returncode, result.stdout, result.stderr) == (1, '', message), result
print('Placeholder startup, validation and readiness verified')
