# Findings

| ID | Tarefa | Severidade | Categoria | Arquivo | Problema | Correção sugerida | Estado |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T108/4#R1 | T108 | medium | implementation_defect | src/scout_amador/video/encode.py | In a file whose video track starts later than its sound, a clip starts on an earlier frame than its id says, with no warning. With the video 0.1 s late at 29.97 fps, a clip asked at frame 50 starts on frame 47. The engine numbers frames from the first picture, so the clip's labels would be 3 frames off the game's tables. `cut` did the same before this task. The 101 recordings in data/incoming that can be read all start at 0, so none is affected. | Take the start of the video track into account in `_read`, which serves `cut` and `cut_steady`, or refuse such a file when it is added. Test it with a video track that starts 0.1 s after the sound. | aberto |
