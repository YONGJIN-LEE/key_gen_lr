"""
SDD engineer-code calculator core (ported from the verified JS version).

Password is derived from the SEED only (+ brand + access option).
The VIN is NOT used to compute the password; it is only used to verify that a
seed belongs to the expected vehicle. The last 6 digits of the VIN and the SDD
session time are always derivable from the seed itself.
"""

BASE_CIPHER_KEY        = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
SEED_CIPHER_VALUES     = 'G7HM8CPLFAQW2R9Y1DE3SVU4O5KTJB6XNIZ0'
PASSWORD_CIPHER_VALUES = 'CPLFAQW2R9Y1DB3SVU4E5K8JO6XNGZTH7IM0'

JAGUAR_OPTIONS = {
    'CA': 'X150_ODO_APP',
    'CL': 'VIN_BLOCK_EDITOR',
    'CP': 'VIN_BYPASS',
    'CR': 'CCF_EDITOR',
    'AC': 'X351_ODO_APP',
    'LC': 'SOFTWARE_DOWNLOAD',
    'PC': 'X250_ODO_APP',
    'RC': 'X351_RECOVER_KEYS',
}

LANDROVER_OPTIONS = {
    'CA': 'TAIWAN_VEHICLE_UPDATE',
    'CL': 'L316_ODO_APP',
    'CP': 'CCF_EDITOR',
    'CR': 'SOFTWARE_DOWNLOAD',
    'AC': 'L322_ERASE_KEYS',
    'LC': 'L322_RECOVER_KEYS',
    'PC': 'L322_ODO_APP',
    'RC': 'OPTION_8',
}


def _cipher_map(keys, values):
    return {k: v for k, v in zip(keys, values)}


_SEED_MAP = _cipher_map(SEED_CIPHER_VALUES, BASE_CIPHER_KEY)
_PW_MAP = _cipher_map(SEED_CIPHER_VALUES, PASSWORD_CIPHER_VALUES)


def detect_brand(vin):
    prefix = vin[:3]
    if prefix == 'SAJ':
        return 'JAG'
    if prefix == 'SAL':
        return 'LR'
    return None


def _is_valid_24h(t):
    if len(t) != 4 or not t.isdigit():
        return False
    h = int(t[:2]); m = int(t[2:])
    return 0 <= h <= 23 and 0 <= m <= 59


def decode_seed(seed):
    """Return (vin_last6, session_time) derived from a 10-char seed, or (None, None)."""
    if len(seed) != 10:
        return None, None
    try:
        s = [ _SEED_MAP[c] for c in seed ]
    except KeyError:
        return None, None
    # mapping (see JS checkSeedFormat)
    vin = ['0'] * 6
    t = ['0'] * 4
    vin[0] = s[0]; t[0] = s[1]; vin[2] = s[2]; t[1] = s[3]
    vin[3] = s[4]; t[2] = s[5]; vin[4] = s[6]; t[3] = s[7]
    vin[5] = s[8]; vin[1] = s[9]
    return ''.join(vin), ''.join(t)


def options_for(brand):
    return JAGUAR_OPTIONS if brand == 'JAG' else LANDROVER_OPTIONS


def create_sdd_engineer_code(seed, vin, brand, access_option):
    """
    seed: 10-char SDD seed (required).
    vin: optional. '' / None allowed (seed-only). 6 or 17 chars otherwise.
    brand: 'JAG' or 'LR' (auto-detected when a 17-char VIN is given).
    access_option: 2-char option key (e.g. 'CP').

    Returns dict: {error, password, brand, seed_vin, seed_time, warning}
    """
    seed = (seed or '').upper().strip()
    vin = (vin or '').upper().strip()

    if len(seed) != 10:
        return {'error': 'Seed must be exactly 10 characters.', 'password': None, 'brand': brand}

    # auto-detect brand from a full VIN
    if len(vin) == 17:
        db = detect_brand(vin)
        if db:
            brand = db
    elif vin and len(vin) not in (6, 17):
        return {'error': 'VIN must be the full 17 characters or the last 6 (or left blank).',
                'password': None, 'brand': brand}

    seed_vin, seed_time = decode_seed(seed)
    if seed_vin is None:
        return {'error': 'Seed is not valid (contains characters outside the cipher).',
                'password': None, 'brand': brand}
    if not _is_valid_24h(seed_time):
        return {'error': 'Seed contains an invalid time value: %s' % seed_time,
                'password': None, 'brand': brand}

    warning = None
    if vin:
        last6 = vin[-6:]
        if last6 != seed_vin:
            return {'error': 'Seed does not match the provided VIN. Seed is for VIN ending in: %s' % seed_vin,
                    'password': None, 'brand': brand}

    opts = options_for(brand)
    if access_option not in opts:
        return {'error': 'Invalid access option %s for brand %s.' % (access_option, brand),
                'password': None, 'brand': brand}

    # build the 10-char base password from the seed
    idx = [5, 3, 0, 6, 9, 1, 7, 8, 2, 4]
    try:
        pw = ''.join(_PW_MAP[seed[i]] for i in idx)
    except KeyError:
        return {'error': 'Seed is not valid (contains characters outside the cipher).',
                'password': None, 'brand': brand}

    padding = 'CC'
    if brand == 'JAG':
        code = pw + access_option + padding
    else:  # LR
        code = pw + padding + access_option

    if not vin:
        warning = 'VIN not entered - seed decodes to VIN ending in %s. Verify against the vehicle.' % seed_vin

    return {'error': None, 'password': code, 'brand': brand,
            'seed_vin': seed_vin, 'seed_time': seed_time, 'warning': warning}


if __name__ == '__main__':
    # self-test (matches the Python/JS reference: PP1WFPP2AQCRCC)
    r = create_sdd_engineer_code('W787C7P7LM', 'SAJAA01A12AB34567', 'JAG', 'CR')
    print('with VIN :', r['password'], '| err:', r['error'])
    assert r['password'] == 'PP1WFPP2AQCRCC', 'MISMATCH'
    r2 = create_sdd_engineer_code('W787C7P7LM', '', 'JAG', 'CR')
    print('seed-only:', r2['password'], '| warn:', r2['warning'])
    assert r2['password'] == 'PP1WFPP2AQCRCC', 'MISMATCH seed-only'
    r3 = create_sdd_engineer_code('W787C7P7LM', '999999', 'JAG', 'CR')
    print('mismatch :', r3['error'])
    print('ALL OK')
