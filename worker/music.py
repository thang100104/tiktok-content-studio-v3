"""Original synthesized ambient score and restrained scene accents. No samples."""
from array import array
import math
import wave


def compose(path, seconds, mood='mystery', boundaries=()):
    rate = 22050
    roots = {'mystery': 110, 'suspense': 98, 'calm': 130.81, 'curious': 146.83,
             'hopeful': 164.81, 'electronic': 123.47}
    root = roots[mood]
    tones = [root, root * 1.5, root * (1.1892 if mood in ('mystery', 'suspense') else 1.2599)]
    with wave.open(str(path), 'wb') as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        # Stream one second at a time, <100KB extra RAM even for90s.
        for start in range(math.ceil(seconds)):
            data = array('h')
            for n in range(min(rate, round((seconds - start) * rate))):
                t = start + n / rate
                envelope = min(1, t / 2, max(0, (seconds - t) / 2))
                pad = sum(math.sin(2 * math.pi * f * t + .2 * math.sin(t * .4)) for f in tones) / 3
                pulse = .7 + .3 * math.sin(t * .6)
                accent = 0
                for boundary in boundaries:
                    elapsed = t - boundary
                    if 0 <= elapsed < .22:
                        accent += .1 * math.sin(2 * math.pi * 660 * elapsed) * math.exp(-elapsed * 28)
                data.append(round(max(-1, min(1, .25 * pad * pulse * envelope + accent)) * 32767))
            output.writeframes(data.tobytes())
