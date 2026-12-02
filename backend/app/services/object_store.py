import hashlib
from pathlib import Path


class ObjectStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def put_bytes(self, content: bytes) -> str:
        digest = hashlib.sha256(content).hexdigest()
        target = self.path_for(digest)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            temporary = target.with_suffix(".tmp")
            temporary.write_bytes(content)
            temporary.replace(target)
        return digest

    def path_for(self, digest: str) -> Path:
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
            raise ValueError("invalid SHA-256 content digest")
        target = (self.root / digest[:2] / digest[2:4] / digest).resolve()
        if self.root not in target.parents:
            raise ValueError("object path escapes object store root")
        return target

    def read_bytes(self, digest: str) -> bytes:
        return self.path_for(digest).read_bytes()

    def exists(self, digest: str) -> bool:
        return self.path_for(digest).is_file()

