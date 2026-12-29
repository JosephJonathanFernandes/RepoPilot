from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from repopilot.facts import extract_facts
from repopilot.scanner import scan_repository


class TestFactsManifests(unittest.TestCase):
    def setUp(self) -> None:
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.test_dir)

    def _facts(self):
        return extract_facts(scan_repository(str(self.root)))

    def test_pyproject_pep621_optional_and_dependency_groups(self) -> None:
        (self.root / "pyproject.toml").write_text(
            """
[project]
name = "demo"
dependencies = [
    "fastapi>=0.100",
    "requests @ https://example.com/requests.whl",
]

[project.optional-dependencies]
dev = ["pytest>=8.0"]

[dependency-groups]
lint = ["ruff>=0.6"]
""",
            encoding="utf-8",
        )

        facts = self._facts()
        deps = {dep.name: dep.version for dep in facts.dependencies}
        dev_deps = {dep.name: dep.version for dep in facts.dev_dependencies}
        self.assertEqual(deps["fastapi"], ">=0.100")
        self.assertIn("requests", deps)
        self.assertEqual(dev_deps["pytest"], ">=8.0")
        self.assertEqual(dev_deps["ruff"], ">=0.6")
        self.assertIn("pip", facts.package_managers)
        self.assertIn("FastAPI", facts.frameworks)
        self.assertNotIn("pytest", facts.frameworks)

    def test_pyproject_poetry_groups_and_table_versions(self) -> None:
        (self.root / "pyproject.toml").write_text(
            """
[tool.poetry]
name = "demo"

[tool.poetry.dependencies]
python = "^3.9"
django = "^4.2"
requests = { version = "^2.31", extras = ["socks"] }

[tool.poetry.group.dev.dependencies]
pytest = "^8.1"
""",
            encoding="utf-8",
        )

        facts = self._facts()
        deps = {dep.name: dep.version for dep in facts.dependencies}
        dev_deps = {dep.name: dep.version for dep in facts.dev_dependencies}
        self.assertEqual(facts.package_managers, ["poetry"])
        self.assertEqual(deps["django"], "^4.2")
        self.assertEqual(deps["requests"], "^2.31")
        self.assertEqual(dev_deps["pytest"], "^8.1")
        self.assertNotIn("python", deps)
        self.assertIn("Django", facts.frameworks)
        self.assertNotIn("pytest", facts.frameworks)

    def test_pipfile_and_setup_cfg(self) -> None:
        (self.root / "Pipfile").write_text(
            """
[packages]
flask = "*"
requests = { version = ">=2.28" }

[dev-packages]
pytest = "==8.0.0"
""",
            encoding="utf-8",
        )
        (self.root / "setup.cfg").write_text(
            """
[options]
install_requires =
    fastapi>=0.100
    click==8.1.7
""",
            encoding="utf-8",
        )

        facts = self._facts()
        deps = {dep.name: dep.version for dep in facts.dependencies}
        dev_deps = {dep.name: dep.version for dep in facts.dev_dependencies}
        self.assertIn("pipenv", facts.package_managers)
        self.assertIn("pip", facts.package_managers)
        self.assertEqual(deps["flask"], "*")
        self.assertEqual(deps["requests"], ">=2.28")
        self.assertEqual(deps["click"], "==8.1.7")
        self.assertEqual(dev_deps["pytest"], "==8.0.0")
        self.assertIn("FastAPI", facts.frameworks)
        self.assertIn("Flask", facts.frameworks)
        self.assertIn("Click", facts.frameworks)
        self.assertNotIn("pytest", facts.frameworks)

    def test_cargo_go_and_pom_manifests(self) -> None:
        (self.root / "Cargo.toml").write_text(
            """
[package]
name = "demo"

[dependencies]
tokio = { version = "1.38", features = ["full"] }
serde = "1.0"

[dev-dependencies]
tempfile = "3"
""",
            encoding="utf-8",
        )
        (self.root / "go.mod").write_text(
            """
module example.com/demo

go 1.21

require (
    github.com/gin-gonic/gin v1.9.1
    github.com/spf13/cobra v1.8.0
)

require github.com/labstack/echo/v4 v4.11.0
""",
            encoding="utf-8",
        )
        (self.root / "pom.xml").write_text(
            """
<project>
  <dependencies>
    <dependency>
      <groupId>org.springframework.boot</groupId>
      <artifactId>spring-boot-starter-web</artifactId>
      <version>3.2.0</version>
    </dependency>
    <dependency>
      <groupId>org.junit.jupiter</groupId>
      <artifactId>junit-jupiter</artifactId>
    </dependency>
  </dependencies>
</project>
""",
            encoding="utf-8",
        )
        (self.root / "App.java").touch()

        facts = self._facts()
        deps = {dep.name: dep.version for dep in facts.dependencies}
        dev_deps = {dep.name: dep.version for dep in facts.dev_dependencies}
        self.assertEqual(deps["tokio"], "1.38")
        self.assertEqual(deps["serde"], "1.0")
        self.assertEqual(dev_deps["tempfile"], "3")
        self.assertEqual(deps["github.com/gin-gonic/gin"], "v1.9.1")
        self.assertEqual(deps["org.springframework.boot:spring-boot-starter-web"], "3.2.0")
        self.assertEqual(deps["org.junit.jupiter:junit-jupiter"], "")
        self.assertEqual(facts.languages, {"Java": 1})
        self.assertTrue({"cargo", "go modules", "maven"} <= set(facts.package_managers))
        for framework in ("Gin", "Cobra", "Echo", "Spring Boot"):
            self.assertIn(framework, facts.frameworks)
        self.assertNotIn("Rust/Cargo", facts.frameworks)
        self.assertNotIn("Go modules", facts.frameworks)

    def test_nested_manifests_are_listed_but_not_parsed_as_root(self) -> None:
        (self.root / "package.json").write_text(
            '{"dependencies": {"react": "18.2.0"}}', encoding="utf-8"
        )
        nested = self.root / "packages" / "web"
        nested.mkdir(parents=True)
        (nested / "package.json").write_text('{"dependencies": {"vue": "3.4.0"}}', encoding="utf-8")
        (nested / "src").mkdir()
        (nested / "src" / "app.js").touch()

        facts = self._facts()
        self.assertEqual(facts.manifests, ["package.json", "packages/web/package.json"])
        deps = {dep.name for dep in facts.dependencies}
        self.assertIn("react", deps)
        self.assertNotIn("vue", deps)
        self.assertIn("React", facts.frameworks)
        self.assertNotIn("Vue.js", facts.frameworks)

    def test_requirements_urls_and_dev_file(self) -> None:
        (self.root / "requirements.txt").write_text(
            """
# comment
-r other.txt
git+https://github.com/example/pkg.git#egg=pkg
https://example.com/pkg.whl
requests[socks]>=2.0
flask==3.0  # inline comment
""",
            encoding="utf-8",
        )
        (self.root / "requirements-dev.txt").write_text("black>=24.0\n", encoding="utf-8")

        facts = self._facts()
        deps = {dep.name: dep.version for dep in facts.dependencies}
        dev_deps = {dep.name: dep.version for dep in facts.dev_dependencies}
        self.assertEqual(deps["flask"], "==3.0")
        self.assertEqual(dev_deps["black"], ">=24.0")
        self.assertIn("requests", deps)
        self.assertNotIn("pkg", deps)
        self.assertNotIn("https://example.com/pkg.whl", deps)
        self.assertNotIn("other.txt", deps)
        self.assertIn("Flask", facts.frameworks)


if __name__ == "__main__":
    unittest.main()
