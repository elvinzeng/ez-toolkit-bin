"""Check platform selection without downloading or running release binaries."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


INSTALLER = Path(__file__).resolve().parents[1] / "install.sh"


class InstallPlatformTest(unittest.TestCase):
    def run_installer(self, system, architecture):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        mocks = root / "mocks"
        mocks.mkdir()
        scripts = {
            "uname": '#!/bin/sh\ncase "$1" in -s) echo "$TEST_OS";; -m) echo "$TEST_ARCH";; *) exit 1;; esac\n',
            "curl": '''#!/bin/sh
printf '%s\\n' "$*" >> "$TEST_CURL_LOG"
case "$2" in
    */bootstrap-index.conf)
        for platform in darwin_amd64 darwin_arm64 linux_amd64 linux_arm64 windows_amd64 windows_arm64; do
            printf 'PKG_%s="%s.tar.xz"\\nSHA_%s="unused"\\n' "$platform" "$platform" "$platform"
        done > "$4"
        ;;
    */releases/latest)
        for platform in darwin_amd64 darwin_arm64 linux_amd64 linux_arm64 windows_amd64 windows_arm64; do
            printf '"https://example.invalid/%s.tar.xz"\\n' "$platform"
        done
        ;;
    *) exit 73 ;;
esac
''',
        }
        for name, content in scripts.items():
            path = mocks / name
            path.write_text(content)
            path.chmod(0o755)
        env = dict(os.environ, PATH=f"{mocks}:{os.environ['PATH']}",
                   EZTOOLKIT_ROOT=str(root / "install"), TMPDIR=str(root),
                   TEST_OS=system, TEST_ARCH=architecture,
                   TEST_CURL_LOG=str(root / "curl.log"))
        result = subprocess.run(["sh", str(INSTALLER)], env=env,
                                capture_output=True, text=True, check=False)
        return result, root

    def test_intel_macos_rejected_before_any_download_or_install_directory(self):
        for arch in ("x86_64", "amd64"):
            with self.subTest(architecture=arch):
                result, root = self.run_installer("Darwin", arch)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("macOS requires Apple Silicon (arm64)", result.stderr)
                self.assertFalse((root / "curl.log").exists())
                self.assertFalse((root / "install").exists())

    def test_supported_platforms_select_their_package(self):
        for system, arch, platform in (
            ("Darwin", "arm64", "darwin_arm64"),
            ("Linux", "x86_64", "linux_amd64"),
            ("Linux", "aarch64", "linux_arm64"),
            ("Windows", "amd64", "windows_amd64"),
            ("Windows", "arm64", "windows_arm64"),
        ):
            with self.subTest(platform=platform):
                result, root = self.run_installer(system, arch)
                self.assertEqual(result.returncode, 73, result.stderr)
                calls = (root / "curl.log").read_text().splitlines()
                self.assertEqual(len(calls), 3)
                self.assertIn(f"https://example.invalid/{platform}.tar.xz", calls[-1])


if __name__ == "__main__":
    unittest.main()
