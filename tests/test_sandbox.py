import unittest

from sandbox import run_python


class SandboxTests(unittest.TestCase):
    def test_multiline(self):
        self.assertEqual(run_python("print(input(),input())", "a\nb"), ("a b\n", None))

    def test_no_host_files(self):
        self.assertTrue(run_python("print(open('/etc/passwd').read())", "")[1])

    def test_output_limit(self):
        self.assertTrue(run_python("print('x'*9000)", "")[1])
