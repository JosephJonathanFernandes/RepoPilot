from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from repopilot.metadata import extract_project_metadata
from repopilot.scanner import scan_repository


class TestProjectMetadata(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.test_dir)

    def _write(self, relative_path: str, content: str) -> None:
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def _metadata(self):
        inventory = scan_repository(str(self.root))
        return extract_project_metadata(inventory), inventory

    def test_pyproject_metadata_and_health_signals(self) -> None:
        self._write(
            "pyproject.toml",
            """
[project]
name = "demo-lib"
version = "1.2.3"
description = "A demo library"
license = {text = "MIT"}

[project.urls]
Homepage = "https://example.com/demo"
Repository = "https://github.com/acme/demo"
""",
        )
        self._write("src/demo_lib/__init__.py", "__version__ = '1.2.3'\n\nhello = 'world'\n")
        self._write("tests/test_demo.py", "def test_ok():\n    assert True\n")
        self._write(".github/workflows/ci.yml", "name: CI\n")
        self._write("Dockerfile", "FROM python:3.12\n")
        self._write("LICENSE", "MIT License\n")
        self._write("README.md", "# Demo\n")

        metadata, inventory = self._metadata()

        self.assertEqual(metadata.name, "demo-lib")
        self.assertEqual(metadata.version, "1.2.3")
        self.assertEqual(metadata.description, "A demo library")
        self.assertEqual(metadata.license, "MIT")
        self.assertEqual(metadata.homepage, "https://example.com/demo")
        self.assertEqual(metadata.repository_url, "https://github.com/acme/demo")
        self.assertEqual(metadata.license_files, ["LICENSE"])
        self.assertEqual(metadata.ci_files, [".github/workflows/ci.yml"])
        self.assertTrue(metadata.has_tests)
        self.assertTrue(metadata.has_docker)
        expected_lines = sum(
            info.line_count or 0 for info in inventory.files if info.extension == ".py"
        )
        self.assertEqual(metadata.lines_by_language, {"Python": expected_lines})

    def test_poetry_metadata(self) -> None:
        self._write(
            "pyproject.toml",
            """
[tool.poetry]
name = "poetry-demo"
version = "0.4.0"
description = "Poetry project"
license = "Apache-2.0"
homepage = "https://poetry.example.com"
repository = "https://github.com/acme/poetry-demo"
""",
        )
        metadata, _ = self._metadata()
        self.assertEqual(metadata.name, "poetry-demo")
        self.assertEqual(metadata.version, "0.4.0")
        self.assertEqual(metadata.description, "Poetry project")
        self.assertEqual(metadata.license, "Apache-2.0")
        self.assertEqual(metadata.homepage, "https://poetry.example.com")
        self.assertEqual(metadata.repository_url, "https://github.com/acme/poetry-demo")

    def test_setup_cfg_metadata(self) -> None:
        self._write(
            "setup.cfg",
            """
[metadata]
name = cfg-demo
version = 2.0.1
description = Configured package
license = BSD-3-Clause
url = https://cfg.example.com
""",
        )
        metadata, _ = self._metadata()
        self.assertEqual(metadata.name, "cfg-demo")
        self.assertEqual(metadata.version, "2.0.1")
        self.assertEqual(metadata.description, "Configured package")
        self.assertEqual(metadata.license, "BSD-3-Clause")
        self.assertEqual(metadata.homepage, "https://cfg.example.com")

    def test_package_json_metadata(self) -> None:
        self._write(
            "package.json",
            """
{
  "name": "widget",
  "version": "3.1.0",
  "description": "A widget library",
  "license": {"type": "ISC"},
  "homepage": "https://widget.example.com",
  "repository": {"type": "git", "url": "git+https://github.com/acme/widget.git"}
}
""",
        )
        metadata, _ = self._metadata()
        self.assertEqual(metadata.name, "widget")
        self.assertEqual(metadata.version, "3.1.0")
        self.assertEqual(metadata.description, "A widget library")
        self.assertEqual(metadata.license, "ISC")
        self.assertEqual(metadata.homepage, "https://widget.example.com")
        self.assertEqual(metadata.repository_url, "https://github.com/acme/widget.git")

    def test_cargo_package_and_workspace_inheritance(self) -> None:
        self._write(
            "Cargo.toml",
            """
[package]
name = "crate-demo"
version = "0.7.0"
description = "Rust demo crate"
license = "MIT OR Apache-2.0"
homepage = "https://crate.example.com"
repository = "https://github.com/acme/crate-demo"
""",
        )
        metadata, _ = self._metadata()
        self.assertEqual(metadata.name, "crate-demo")
        self.assertEqual(metadata.version, "0.7.0")
        self.assertEqual(metadata.description, "Rust demo crate")
        self.assertEqual(metadata.license, "MIT OR Apache-2.0")
        self.assertEqual(metadata.homepage, "https://crate.example.com")
        self.assertEqual(metadata.repository_url, "https://github.com/acme/crate-demo")

    def test_cargo_workspace_package_fallback(self) -> None:
        self._write(
            "Cargo.toml",
            """
[workspace.package]
version = "9.0.0"
description = "Workspace defaults"
license = "MIT"
repository = "https://github.com/acme/workspace"
""",
        )
        metadata, _ = self._metadata()
        self.assertEqual(metadata.version, "9.0.0")
        self.assertEqual(metadata.description, "Workspace defaults")
        self.assertEqual(metadata.license, "MIT")
        self.assertEqual(metadata.repository_url, "https://github.com/acme/workspace")

    def test_go_mod_major_version_suffix(self) -> None:
        self._write("go.mod", "module github.com/acme/widget/v2\n\ngo 1.22\n")
        metadata, _ = self._metadata()
        self.assertEqual(metadata.name, "widget")
        self.assertEqual(metadata.repository_url, "https://github.com/acme/widget")

    def test_pom_ignores_parent_identity_and_extracts_license(self) -> None:
        self._write(
            "pom.xml",
            """
<project>
  <parent>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-parent</artifactId>
    <version>3.2.0</version>
  </parent>
  <artifactId>spring-petclinic</artifactId>
  <version>3.1.0</version>
  <description>Sample Spring application</description>
  <url>https://petclinic.example.com</url>
  <licenses>
    <license>
      <name>Apache License 2.0</name>
    </license>
  </licenses>
</project>
""",
        )
        metadata, _ = self._metadata()
        self.assertEqual(metadata.name, "spring-petclinic")
        self.assertEqual(metadata.version, "3.1.0")
        self.assertEqual(metadata.description, "Sample Spring application")
        self.assertEqual(metadata.homepage, "https://petclinic.example.com")
        self.assertEqual(metadata.license, "Apache License 2.0")

    def test_cmake_project_metadata(self) -> None:
        self._write(
            "CMakeLists.txt",
            'project(DemoApp VERSION 1.4.2 DESCRIPTION "Demo C++ app" '
            'HOMEPAGE_URL "https://demo.example.com")\n',
        )
        metadata, _ = self._metadata()
        self.assertEqual(metadata.name, "DemoApp")
        self.assertEqual(metadata.version, "1.4.2")
        self.assertEqual(metadata.description, "Demo C++ app")
        self.assertEqual(metadata.homepage, "https://demo.example.com")

    def test_readme_fallback_and_license_file_detection(self) -> None:
        self._write("README.md", "\n# Fallback Project\n\nSome description.\n")
        self._write("LICENSE.txt", "MIT\n")
        self._write(".circleci/config.yml", "version: 2.1\n")
        self._write("Jenkinsfile", "pipeline {}\n")
        self._write("docker-compose.yml", "services: {}\n")

        metadata, _ = self._metadata()

        self.assertEqual(metadata.name, "Fallback Project")
        self.assertEqual(metadata.license, "see LICENSE.txt")
        self.assertEqual(metadata.license_files, ["LICENSE.txt"])
        self.assertEqual(metadata.ci_files, [".circleci/config.yml", "Jenkinsfile"])
        self.assertTrue(metadata.has_docker)
        self.assertFalse(metadata.has_tests)

    def test_readme_rst_setext_title(self) -> None:
        self._write("README.rst", "RST Project\n===========\n")
        metadata, _ = self._metadata()
        self.assertEqual(metadata.name, "RST Project")

    def test_readme_title_strips_markdown_badges_and_links(self) -> None:
        self._write(
            "README.md",
            "# [React](https://react.dev/) &middot; "
            "[![GitHub license](https://img.shields.io/badge/license-MIT-blue.svg)]"
            "(https://github.com/facebook/react/blob/main/LICENSE)\n\n"
            "React is a library.\n",
        )
        metadata, _ = self._metadata()
        self.assertEqual(metadata.name, "React")

    def test_readme_title_skips_leading_badges(self) -> None:
        self._write(
            "README.md",
            "[![Build](https://img.shields.io/badge/build-passing.svg)](https://example.com)\n\n"
            "# Actual Project\n",
        )
        metadata, _ = self._metadata()
        self.assertEqual(metadata.name, "Actual Project")

    def test_malformed_manifests_do_not_crash(self) -> None:
        self._write("package.json", "{not valid json")
        self._write("Cargo.toml", "[package\nname = broken")
        self._write("setup.cfg", "not a valid ini file\n")
        self._write("pom.xml", "<project><artifactId>")
        self._write("pyproject.toml", "not = [valid")
        metadata, _ = self._metadata()
        self.assertEqual(metadata.name, "")
        self.assertEqual(metadata.version, "")

    def test_test_directory_without_test_files_counts_as_tests(self) -> None:
        self._write("tests/helpers.txt", "helpers\n")
        metadata, _ = self._metadata()
        self.assertTrue(metadata.has_tests)


if __name__ == "__main__":
    unittest.main()
