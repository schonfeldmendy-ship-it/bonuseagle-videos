# Bonus Eagle video tools

Used by Claude to make Bonus Eagle YouTube news videos. See the "bonus-eagle-operator" skill for the full workflow.

- `make_video.py SPEC.py` renders a video (1080p master, final file upscaled to 4K) from a spec file. Needs `pip install kokoro-onnx soundfile scipy pillow numpy`, the Kokoro model files in `tools/models/`, Gemini images in `tools/img/NAME.jpg`.
- `example_spec.py` is a full example (the Cathay Pacific video).
- `preview.py SPEC.py 0,3,7` draws still frames to `tests/` to check the layout before rendering.
- `stitch.py NAME t1 t2 t3 t4` joins 4 zoom screenshots of a Gemini image into `img/NAME.jpg`.
- `beat.py` makes the original background beat (no borrowed music).
- `studio_upload.js` pulls a video from `up/SLUG/` into the YouTube Studio upload dialog.
