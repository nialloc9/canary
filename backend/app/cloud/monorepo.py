import re
from dataclasses import dataclass
from pathlib import Path

TEMPLATES_DIR = Path(__file__).resolve().parents[2] / "templates"
_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
_SKIP = {".DS_Store", "versions.json"}


@dataclass(frozen=True)
class _Source:
    path: str  # relative to the templates dir
    dest: str  # folder inside the monorepo ("" = root)
    versioned: bool = False  # path holds semver subfolders; the newest is used


class MonorepoBuilder:
    """Renders the templates into in-memory file trees. No network or git involved.

    The monorepo is assembled in stages, each pushed when its step happens:

    * ``base_files()``  - at GitHub init: root files and ``warehouse/`` (dbt project)
    * ``cloud_files()`` - at cloud init: ``cloud/`` (Terraform)
    * ``github_actions_files()`` - at ``POST /github/actions``, after GitHub, the cloud and the
      warehouse are all connected: the ``.github/`` workflows that deploy them

    Each cloud provider has its own template folder (``templates/aws``, later ``gcp``...),
    and every one of them renders into the same ``cloud/`` folder of the monorepo.
    """

    BASE = (
        _Source("monorepo", ""),
        _Source("warehouse/scaffold/snowflake", "warehouse", versioned=True),
    )
    CLOUDS: dict[str, tuple[_Source, ...]] = {
        "aws": (
            _Source("aws", ""),
            _Source("terraform/modules/aws-snowflake", "cloud/modules/aws-snowflake", versioned=True),
        ),
    }

    # Workflows depend on the (cloud, warehouse) pair they deploy, so they are templated per pair.
    ACTIONS: dict[tuple[str, str], tuple[_Source, ...]] = {
        ("aws", "snowflake"): (_Source("aws_snowflake_github_actions", ""),),
    }

    def __init__(self, templates_dir: Path = TEMPLATES_DIR) -> None:
        self._root = templates_dir

    def base_files(self) -> dict[str, str]:
        return self._render(self.BASE)

    def cloud_files(self, provider: str) -> dict[str, str]:
        if provider not in self.CLOUDS:
            raise ValueError(f"Unsupported cloud provider: {provider}")
        return self._render(self.CLOUDS[provider])

    def github_actions_files(self, cloud: str = "aws", warehouse: str = "snowflake") -> dict[str, str]:
        if (cloud, warehouse) not in self.ACTIONS:
            raise ValueError(f"No GitHub Actions template for {cloud} + {warehouse}")
        return self._render(self.ACTIONS[(cloud, warehouse)])

    def _render(self, sources: tuple[_Source, ...]) -> dict[str, str]:
        files: dict[str, str] = {}
        for source in sources:
            base = self._root / source.path
            if source.versioned:
                base = base / self._latest_version(base)
            for file in sorted(p for p in base.rglob("*") if p.is_file()):
                rel = file.relative_to(base)
                if file.name in _SKIP or "__pycache__" in rel.parts:
                    continue
                dest = (Path(source.dest) / rel).as_posix()
                files[dest] = file.read_text(encoding="utf-8")
        return files

    @staticmethod
    def _latest_version(base: Path) -> str:
        versions = [d.name for d in base.iterdir() if d.is_dir() and _SEMVER.match(d.name)]
        if not versions:
            raise FileNotFoundError(f"No versioned template found in {base}")
        return max(versions, key=lambda v: tuple(int(n) for n in v.split(".")))
