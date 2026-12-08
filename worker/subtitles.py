"""Phrase-level cues measured from actual synthesized PCM, not guessed timestamps."""
import re


def phrases(text):
    # Prefer punctuation boundaries; keep enough context for natural Vietnamese TTS.
    sentences = re.split(r'(?<=[.!?;,:])\s+', text.strip())
    result = []
    for sentence in sentences:
        words = sentence.split()
        while words:
            take = len(words) if len(words) <= 10 else 7
            result.append(' '.join(words[:take]))
            words = words[take:]
    return result


def stamp(seconds, ass=False):
    ticks = round(max(0, seconds) * (100 if ass else 1000))
    base = 100 if ass else 1000
    second, fraction = divmod(ticks, base)
    minute, second = divmod(second, 60)
    hour, minute = divmod(minute, 60)
    return f'{hour}:{minute:02}:{second:02}.{fraction:02}' if ass else f'{hour:02}:{minute:02}:{second:02},{fraction:03}'


def safe_ass(text):
    # Prevent model text from injecting ASS override tags or line controls.
    return text.replace('\\', '').replace('{', '').replace('}', '').replace('\n', ' ')


def documents(cues, accent='#63D8FF'):
    srt = '\n\n'.join(f"{i+1}\n{stamp(c['start'])} --> {stamp(c['end'])}\n{c['text']}" for i, c in enumerate(cues)) + '\n'
    rgb = accent.lstrip('#')
    colour = '&H00' + rgb[4:6] + rgb[2:4] + rgb[:2] + '&'
    # PlayRes720 scales to1080 automatically. Right margin avoids TikTok actions;
    # baseline at ~72% leaves the caption/avatar/UI areas clear.
    ass = ('[Script Info]\nScriptType: v4.00+\nPlayResX: 720\nPlayResY: 1280\nWrapStyle: 0\nScaledBorderAndShadow: yes\n'
           '[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n'
           'Style: Default,DejaVu Sans,38,&H00FFFFFF,&H00FFFFFF,&H00100C09,&H99000000,-1,0,0,0,100,100,0,0,1,3,1.5,2,48,110,330,1\n'
           '[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n')
    for cue in cues:
        text = safe_ass(cue['text'])
        for key in sorted(cue.get('keywords', []), key=len, reverse=True)[:3]:
            key = safe_ass(key)
            if key:
                text = re.sub(re.escape(key), lambda m: '{\\c' + colour + '}' + m.group(0) + '{\\c&HFFFFFF&}', text, count=1, flags=re.I)
        # Short entrance rather than word-by-word flashing.
        ass += f"Dialogue: 0,{stamp(cue['start'], True)},{stamp(cue['end'], True)},Default,,0,0,0,,{{\\fad(70,60)}}{text}\n"
    return srt, ass
