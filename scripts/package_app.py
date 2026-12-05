"""Create a portable source archive; exclude local sessions, databases and tooling."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
release=ROOT/'release'
release.mkdir(exist_ok=True)
excluded={'.git','.venv','.local','.pytest_cache','__pycache__','node_modules','dist','release'}
files=[path for path in ROOT.rglob('*') if path.is_file()
       and not any(part in excluded for part in path.relative_to(ROOT).parts)
       and path.name not in {'.env','.DS_Store'} and path.suffix not in {'.pyc','.db','.zip','.mp4','.mov','.m4a'}]
manifest={str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(files)}
with ZipFile(release/'orchard-app.zip','w',ZIP_DEFLATED) as archive:
    for path in sorted(files):
        archive.write(path,'safeose-shopping/'+str(path.relative_to(ROOT)))
    archive.writestr('safeose-shopping/SOURCE_SHA256.json',json.dumps(manifest,indent=2)+'\n')
with ZipFile(release/'orchard-app.zip') as archive:
    assert archive.testzip() is None
print(f'Packaged {len(files)} files: {release / "orchard-app.zip"}')
