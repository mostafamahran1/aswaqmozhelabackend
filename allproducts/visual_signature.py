from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

_RESAMPLE = getattr(getattr(Image, 'Resampling', Image), 'LANCZOS')
SIGNATURE_LENGTH = 129
MIN_VISUAL_SCORE = 0.55


class VisualImageError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def signature_from_bytes(raw):
    if not raw:
        raise VisualImageError('الصورة فاضية.')
    if len(raw) > 8 * 1024 * 1024:
        raise VisualImageError('الصورة أكبر من 8 ميجا.')
    try:
        image = Image.open(BytesIO(raw))
        image = ImageOps.exif_transpose(image)
        image.load()
    except (UnidentifiedImageError, OSError, ValueError):
        raise VisualImageError('الملف مش صورة صالحة.')
    if image.mode != 'RGB':
        image = image.convert('RGB')
    return _signature(image)


def visual_score(left, right):
    if len(left) != SIGNATURE_LENGTH or len(right) != SIGNATURE_LENGTH:
        return 0.0
    full_hash = 1 - (_hamming(left[:16], right[:16]) / 64)
    center_hash = 1 - (_hamming(left[16:32], right[16:32]) / 64)
    mean_color = _rgb_sim(left[32:38], right[32:38])
    color = _nibble_cosine(left[38:102], right[38:102])
    layout = _nibble_match(left[102:], right[102:])
    return (
        (0.08 * full_hash)
        + (0.10 * center_hash)
        + (0.46 * mean_color)
        + (0.22 * color)
        + (0.14 * layout)
    )


def _signature(image):
    center = _center(image)
    return _dhash(image) + _dhash(center) + _mean_hex(center) + _hist(center) + _grid(image)


def _center(image):
    width, height = image.size
    side = max(1, int(min(width, height) * 0.66))
    left = max(0, (width - side) // 2)
    top = max(0, (height - side) // 2)
    return image.crop((left, top, left + side, top + side))


def _dhash(image):
    small = image.resize((9, 8), _RESAMPLE).convert('L')
    pixels = list(small.getdata())
    bits = 0
    for y in range(8):
        row = y * 9
        for x in range(8):
            bits = (bits << 1) | (1 if pixels[row + x] > pixels[row + x + 1] else 0)
    return f'{bits:016x}'


def _mean_hex(image):
    red, green, blue = image.resize((1, 1), _RESAMPLE).getpixel((0, 0))
    return f'{red:02x}{green:02x}{blue:02x}'


def _rgb_sim(left, right):
    left_rgb = [int(left[index:index + 2], 16) for index in (0, 2, 4)]
    right_rgb = [int(right[index:index + 2], 16) for index in (0, 2, 4)]
    distance = sum((a - b) ** 2 for a, b in zip(left_rgb, right_rgb)) ** 0.5
    return max(0.0, 1 - (distance / 300))


def _hist(image):
    small = image.resize((24, 24), _RESAMPLE)
    bins = [0] * 64
    for red, green, blue in small.getdata():
        bins[((red // 64) * 16) + ((green // 64) * 4) + (blue // 64)] += 1
    peak = max(bins) or 1
    return ''.join(f'{min(15, int(round(value * 15 / peak))):x}' for value in bins)


def _grid(image):
    width, height = image.size
    chars = []
    for row in range(3):
        for col in range(3):
            crop = image.crop((
                col * width // 3,
                row * height // 3,
                (col + 1) * width // 3 or 1,
                (row + 1) * height // 3 or 1,
            ))
            red, green, blue = crop.resize((1, 1), _RESAMPLE).getpixel((0, 0))
            chars.append(f'{red // 16:x}{green // 16:x}{blue // 16:x}')
    return ''.join(chars)


def _hamming(left, right):
    return (int(left, 16) ^ int(right, 16)).bit_count()


def _nibble_cosine(left, right):
    pairs = [(_nibble(left[i]), _nibble(right[i])) for i in range(len(left))]
    dot = sum(a * b for a, b in pairs)
    left_norm = sum(a * a for a, _ in pairs) ** 0.5
    right_norm = sum(b * b for _, b in pairs) ** 0.5
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)


def _nibble_match(left, right):
    if not left:
        return 0.0
    same = 0
    for index in range(0, len(left), 3):
        distance = (
            abs(_nibble(left[index]) - _nibble(right[index]))
            + abs(_nibble(left[index + 1]) - _nibble(right[index + 1]))
            + abs(_nibble(left[index + 2]) - _nibble(right[index + 2]))
        )
        same += max(0, 1 - (distance / 24))
    return same / (len(left) / 3)


def _nibble(char):
    return int(char, 16)
