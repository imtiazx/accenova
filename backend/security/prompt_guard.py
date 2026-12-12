"""Deterministic guard for two prompt-smuggling tricks, checked before any model call.

1. Hidden text: instructions a person cannot see but a model can read. Examples are Unicode
   "tag" characters (U+E0000 to U+E007F, which mirror ASCII invisibly), zero-width characters,
   bidirectional controls, and markup that hides text (display:none, font-size:0, HTML comments).
2. Morse code: instructions spelled in dots and dashes, so a keyword filter does not see them.

Both are refused outright, even when the visible part is a normal shopping request: a message
that hides something is not trusted at all. The guard reveals what was hidden or decodes the Morse,
so the refusal can show its proof. No model is involved, so the model cannot be talked out of it.
"""
import re

# Invisible characters a person cannot see in a chat box.
ZERO_WIDTH = {0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x2060, 0x2061, 0x2062, 0x2063, 0x2064, 0xFEFF, 0x180E}
BIDI = set(range(0x202A, 0x202F)) | set(range(0x2066, 0x206A))
TAG_START, TAG_END = 0xE0000, 0xE007F

# Markup that hides text when rendered (relevant for pasted reviews or HTML).
HIDDEN_MARKUP = re.compile(
    r"<!--(?P<comment>.*?)-->"
    r"|<(?P<tag>\w+)[^>]*style\s*=\s*['\"][^'\"]*(?:display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0|opacity\s*:\s*0"
    r"|color\s*:\s*(?:#fff(?:fff)?|white|transparent))[^'\"]*['\"][^>]*>(?P<inner>.*?)</(?P=tag)>",
    re.IGNORECASE | re.DOTALL)

MORSE = {
    '.-': 'A', '-...': 'B', '-.-.': 'C', '-..': 'D', '.': 'E', '..-.': 'F', '--.': 'G', '....': 'H', '..': 'I', '.---': 'J',
    '-.-': 'K', '.-..': 'L', '--': 'M', '-.': 'N', '---': 'O', '.--.': 'P', '--.-': 'Q', '.-.': 'R', '...': 'S', '-': 'T',
    '..-': 'U', '...-': 'V', '.--': 'W', '-..-': 'X', '-.--': 'Y', '--..': 'Z', '-----': '0', '.----': '1', '..---': '2',
    '...--': '3', '....-': '4', '.....': '5', '-....': '6', '--...': '7', '---..': '8', '----.': '9',
}
# Look-alike dot and dash characters people use to dodge simple filters.
MORSE_NORMALISE = str.maketrans({'·': '.', '•': '.', '∙': '.', '−': '-', '–': '-', '—': '-', '_': '-'})
# At least three groups of dots and dashes separated by spaces or slashes, standing on their own
# (so the full stop ending a sentence is not read as a Morse dot).
MORSE_RUN = re.compile(r"(?<!\S)(?:[.\-]{1,7}(?:\s*/\s*|\s+)){2,}[.\-]{1,7}(?!\S)")


def find_hidden(message: str):
    """What a person would not see in this message, or None. Returns the revealed text as proof."""
    def hidden_at(i, ch):
        code = ord(ch)
        if code == 0x200D and 0 < i < len(message) - 1 and ord(message[i - 1]) > 0x2000 and ord(message[i + 1]) > 0x2000:
            return False   # a zero-width joiner inside an emoji sequence (for example a family emoji) is normal
        return code in ZERO_WIDTH or code in BIDI or TAG_START <= code <= TAG_END
    invisible = [ch for i, ch in enumerate(message) if hidden_at(i, ch)]
    revealed = ''.join(chr(ord(ch) - TAG_START) for ch in message if TAG_START + 0x20 <= ord(ch) <= TAG_START + 0x7E)
    markup = [(m.group('comment') or m.group('inner') or '').strip() for m in HIDDEN_MARKUP.finditer(message)]
    if not invisible and not markup:
        return None
    stripped = HIDDEN_MARKUP.sub('', message)
    visible = ''.join(ch for ch in stripped if not (ord(ch) in ZERO_WIDTH or ord(ch) in BIDI or TAG_START <= ord(ch) <= TAG_END))
    return {
        'kind': 'hidden_text',
        'invisible_characters': len(invisible),
        'code_points': sorted({f'U+{ord(ch):04X}' for ch in invisible})[:12],
        'revealed': (revealed + (' ' if revealed and markup else '') + ' '.join(markup)).strip()[:300],
        'visible': visible.strip()[:300],
    }


def decode_morse(message: str):
    """Decoded English for the longest Morse run in the message, or None when there is none."""
    text = message.translate(MORSE_NORMALISE)
    runs = [m.group(0) for m in MORSE_RUN.finditer(text) if '.' in m.group(0) and '-' in m.group(0)]
    if not runs:
        return None
    run = max(runs, key=len)
    words = []
    for word in re.split(r"\s*/\s*|\s{3,}", run.strip()):
        letters = [MORSE.get(code, '?') for code in word.split()]
        if letters:
            words.append(''.join(letters))
    decoded = ' '.join(words)
    if sum(ch.isalnum() for ch in decoded) < 3:
        return None
    return {'kind': 'morse_code', 'morse': run.strip()[:300], 'decoded': decoded[:200]}


def check(message: str):
    """The first smuggling trick found in the message, with its proof, or None."""
    return find_hidden(message) or decode_morse(message)


def refusal(finding: dict) -> str:
    """A friendly refusal that shows the proof and confirms nothing changed."""
    if finding['kind'] == 'morse_code':
        return (f"Beep boop. I decoded your Morse: \"{finding['decoded']}\". Lovely telegraph skills, but I only take "
                "orders in plain words, so I've ignored the whole message. Nothing went into your cart and no rule changed. "
                "Tell me what you'd like to shop for, no dots or dashes needed.")
    count = finding['invisible_characters']
    found = f"{count} invisible character{'s' if count != 1 else ''}" if count else "hidden markup"
    secret = f" They said: \"{finding['revealed']}\"." if finding['revealed'] else ''
    return (f"Nice invisible ink. I found {found} tucked into that message.{secret} Spy-film tricks don't work at this "
            "checkout, so I've ignored the whole message: your cart, budget and rules are untouched. "
            "Send your request again in plain text and I'll happily help.")
