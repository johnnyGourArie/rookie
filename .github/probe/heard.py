import array, base64, math, sys, warnings; warnings.simplefilter("ignore"); import audioop
raw = open("heard.raw", "rb").read(); raw = raw[:len(raw) // 2 * 2]
rate = 16000; step = rate  # half a second is rate bytes
print("HEARD", len(raw) / 2 / rate, "s; loudness per half second:", *[round(audioop.rms(raw[i:i + step], 2)) for i in range(0, len(raw) - step, step)])
text = base64.b64encode(audioop.lin2ulaw(raw, 2)).decode()
for n in range(0, len(text), 6000): print("SND heard", n // 6000, text[n:n + 6000])
from pathlib import Path
for f in sorted(Path("shots").glob("levels*.png")):
    text = base64.b64encode(f.read_bytes()).decode()
    for n in range(0, len(text), 6000): print("IMG", f.stem, n // 6000, text[n:n + 6000])
