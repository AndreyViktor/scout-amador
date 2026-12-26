"""Video clips that a page makes when it asks for them, in a folder that goes away with the page."""

import threading
from collections.abc import Callable
from pathlib import Path

from scout_amador.core.errors import ScoutError


class MadeClips:
    """Each clip is made once, one at a time. They are footage: whoever gives the folder removes it."""

    def __init__(self, folder: Path):
        self._folder = folder
        self._making = threading.Lock()
        self._closed = False

    def get(self, name: str, make: Callable[[Path], None]) -> Path:
        """The clip with this name. The first time, `make` writes it to the path it is given."""
        out = self._folder / f"{name}.mp4"
        if out.exists():
            return out
        with self._making:
            if self._closed:
                raise ScoutError("the command has stopped")
            if not out.exists():
                tmp = self._folder / f".{name}.part.mp4"  # half a clip never looks finished
                try:
                    make(tmp)
                    tmp.replace(out)
                except BrokenPipeError as e:
                    raise ScoutError("ffmpeg stopped while making the clip: see the terminal") from e
                finally:
                    tmp.unlink(missing_ok=True)
        return out

    def close(self) -> None:
        """Wait for the clip being made, and make no more, so that the folder can go."""
        self._closed = True
        with self._making:
            pass
