# Learning wiki

A static web page explaining the project, the labs and the graphs.

```bash
python3 -m http.server 8088 --bind 127.0.0.1 -d docs/wiki
```

Then open <http://localhost:8088>. Opening `index.html` directly also works.

To refresh the screenshots, start the labs and send traffic, then run `python docs/wiki/capture.py`
(needs `pip install playwright` and Google Chrome).
