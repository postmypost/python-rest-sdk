"""Generate only the v5 package with OpenAPI Generator 7.28.0."""

import re
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile


def generate(jar: Path, schema: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    version = re.search(r'^version = "([^"]+)"', (root / "pyproject.toml").read_text(), re.M)[1]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        # The stock from_dict inserts None for every missing key, so a PATCH
        # changing only color also removes the avatar. Let Pydantic validate
        # the original keys and preserve model_fields_set, including nulls.
        with ZipFile(jar) as archive:
            template = archive.read("python/model_generic.mustache").decode()
        start = template.index("        _obj = cls.model_validate({")
        end = template.index("        })\n", start) + len("        })\n")
        template = template[:start] + "        _obj = cls.model_validate(obj)\n" + template[end:]
        (work / "model_generic.mustache").write_text(template)
        subprocess.run([
            "java", "-jar", jar, "generate", "-g", "python", "-i", schema,
            "-t", work, "-o", work / "output",
            "--global-property", "apiTests=false,modelTests=false,apiDocs=false,modelDocs=false",
            "--additional-properties", "packageName=postmypost_rest_sdk.v5,"
            f"projectName=PostmypostRestSdk,packageVersion={version},generateSourceCodeOnly=true",
        ], check=True)
        package = Path("postmypost_rest_sdk/v5")
        for file in (work / "output" / package).rglob("*.py"):
            target = root / file.relative_to(work / "output")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("\n".join(line.rstrip() for line in file.read_text().splitlines()).rstrip() + "\n")


if __name__ == "__main__":
    generate(Path(sys.argv[1]), Path(sys.argv[2]))
