"""Ícones das unidades: estilo Silhueta com a nau de vela latina (escolhido em dez/2026).

Cada ícone é um SVG com {F} (cor do Reino) e {K} (tinta). Para trocar o desenho, edite as formas aqui.
"""
import re

PECAS = {
    'A': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-5 -5 110 110"><g fill="{K}" stroke="{K}" stroke-width="7" stroke-linejoin="round" stroke-linecap="round"><circle cx="38" cy="19" r="9"/><path d="M28,30 L48,30 L52,62 L24,62 Z"/><path d="M28,62 L36,62 L34,92 L26,92 Z"/><path d="M40,62 L48,62 L56,92 L48,92 Z"/><path d="M44,33 L72,36 L72,42 L44,40 Z"/><path d="M70,6 Q96,48 70,90 L74,90 Q102,48 74,6 Z"/><path d="M18,30 L28,26 L32,52 L22,54 Z"/></g><g fill="{F}" stroke="none"><circle cx="38" cy="19" r="9"/><path d="M28,30 L48,30 L52,62 L24,62 Z"/><path d="M28,62 L36,62 L34,92 L26,92 Z"/><path d="M40,62 L48,62 L56,92 L48,92 Z"/><path d="M44,33 L72,36 L72,42 L44,40 Z"/><path d="M70,6 Q96,48 70,90 L74,90 Q102,48 74,6 Z"/><path d="M18,30 L28,26 L32,52 L22,54 Z"/></g><g fill="none" stroke="{K}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M72,8 L46,38 L72,88"/><path d="M46,38 L92,38"/><path d="M92,38 L86,34 M92,38 L86,42"/><path d="M26,46 L50,46"/></g></svg>',
    'I': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-5 -5 110 110"><g fill="{K}" stroke="{K}" stroke-width="7" stroke-linejoin="round" stroke-linecap="round"><circle cx="42" cy="18" r="9"/><path d="M31,17 C31,7 36,3 42,3 C48,3 53,7 53,17 Z"/><path d="M30,30 L54,30 L58,64 L26,64 Z"/><path d="M29,64 L38,64 L36,93 L28,93 Z"/><path d="M46,64 L55,64 L59,93 L50,93 Z"/><path d="M54,36 L70,52 L66,57 L50,42 Z"/><path d="M80,2 L85,15 L82,15 L82,97 L78,97 L78,15 L75,15 Z"/><path d="M16,32 L46,32 L46,58 C46,72 38,82 31,88 C24,82 16,72 16,58 Z"/></g><g fill="{F}" stroke="none"><circle cx="42" cy="18" r="9"/><path d="M31,17 C31,7 36,3 42,3 C48,3 53,7 53,17 Z"/><path d="M30,30 L54,30 L58,64 L26,64 Z"/><path d="M29,64 L38,64 L36,93 L28,93 Z"/><path d="M46,64 L55,64 L59,93 L50,93 Z"/><path d="M54,36 L70,52 L66,57 L50,42 Z"/><path d="M80,2 L85,15 L82,15 L82,97 L78,97 L78,15 L75,15 Z"/><path d="M16,32 L46,32 L46,58 C46,72 38,82 31,88 C24,82 16,72 16,58 Z"/></g><g fill="none" stroke="{K}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M31,35 L31,84 M19,50 L43,50"/><path d="M42,4 L42,24"/><circle cx="72" cy="54" r="3"/></g></svg>',
    'K': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-5 -5 110 110"><g fill="{K}" stroke="{K}" stroke-width="7" stroke-linejoin="round" stroke-linecap="round"><ellipse cx="46" cy="60" rx="30" ry="13"/><path d="M62,54 C64,40 70,28 78,22 L80,12 L86,20 C93,24 98,32 98,40 L88,44 L82,40 L78,58 Z"/><path d="M18,56 C10,64 8,76 10,86 C16,78 20,70 24,64 Z"/><rect x="22" y="66" width="7" height="28" rx="2"/><rect x="34" y="68" width="7" height="26" rx="2"/><rect x="56" y="68" width="7" height="26" rx="2"/><rect x="66" y="66" width="7" height="28" rx="2"/><path d="M36,22 L50,22 L52,50 L34,50 Z"/><rect x="37" y="8" width="12" height="14" rx="3"/><path d="M24,26 L38,26 L38,40 C38,46 31,50 31,50 C31,50 24,46 24,40 Z"/><path d="M48,34 L96,8 L98,12 L50,40 Z"/></g><g fill="{F}" stroke="none"><ellipse cx="46" cy="60" rx="30" ry="13"/><path d="M62,54 C64,40 70,28 78,22 L80,12 L86,20 C93,24 98,32 98,40 L88,44 L82,40 L78,58 Z"/><path d="M18,56 C10,64 8,76 10,86 C16,78 20,70 24,64 Z"/><rect x="22" y="66" width="7" height="28" rx="2"/><rect x="34" y="68" width="7" height="26" rx="2"/><rect x="56" y="68" width="7" height="26" rx="2"/><rect x="66" y="66" width="7" height="28" rx="2"/><path d="M36,22 L50,22 L52,50 L34,50 Z"/><rect x="37" y="8" width="12" height="14" rx="3"/><path d="M24,26 L38,26 L38,40 C38,46 31,50 31,50 C31,50 24,46 24,40 Z"/><path d="M48,34 L96,8 L98,12 L50,40 Z"/></g><g fill="none" stroke="{K}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M39,15 L47,15"/><path d="M31,28 L31,46 M26,36 L36,36"/><path d="M50,52 L44,70"/></g></svg>',
    'N': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-5 -5 110 110"><g fill="{K}" stroke="{K}" stroke-width="7" stroke-linejoin="round" stroke-linecap="round"><path d="M24,53 L80,12 C85,27 85,43 80,58 L30,58 Z"/><path d="M8.8,62.4 L90.8,-0.4 L93.2,3.6 L11.2,65.6 Z"/></g><g fill="{F}" stroke="none"><path d="M24,53 L80,12 C85,27 85,43 80,58 L30,58 Z"/><path d="M8.8,62.4 L90.8,-0.4 L93.2,3.6 L11.2,65.6 Z"/></g><g fill="none" stroke="{K}" stroke-width="2.6" stroke-linecap="round"><path d="M62,27 L62,57"/></g><g fill="{K}" stroke="{K}" stroke-width="7" stroke-linejoin="round" stroke-linecap="round"><path d="M4,58 C10,63 15,65 22,65 L90,65 L96,58 C94,78 82,91 64,93 L36,93 C20,91 8,77 4,58 Z"/></g><g fill="{F}" stroke="none"><path d="M4,58 C10,63 15,65 22,65 L90,65 L96,58 C94,78 82,91 64,93 L36,93 C20,91 8,77 4,58 Z"/></g><g fill="none" stroke="{K}" stroke-width="2.6" stroke-linecap="round"><path d="M12,75 L90,75"/></g></svg>',
}


def svg(tipo, cor, tinta='#2b2118'):
    return PECAS[tipo].replace('{F}', cor).replace('{K}', tinta)


def embutido(tipo, x, y, tam, cor, tinta='#2b2118', halo='#f6efdc'):
    """Ícone centrado em (x, y), com halo de pergaminho por trás para não sumir sobre a terra do próprio Reino."""
    corpo = re.sub(r'^<svg[^>]*>|</svg>$', '', svg(tipo, cor, tinta))
    sombra = re.sub(r'(fill|stroke)="#[0-9a-fA-F]{6}"', lambda m: f'{m.group(1)}="{halo}"', corpo)
    sombra = re.sub(r'stroke-width="7"', 'stroke-width="17"', sombra).replace('fill="none"', f'fill="{halo}"')
    caixa = f'x="{x - tam / 2:.1f}" y="{y - tam / 2:.1f}" width="{tam:.1f}" height="{tam:.1f}" viewBox="-5 -5 110 110"'
    return (f'<svg {caixa} overflow="visible"><g opacity="0.85">{sombra}</g>{corpo}</svg>')


# ------------------------------------------------------------------ castelos (um ícone por nível de Título)
# Mesmo traço das unidades: contorno externo grosso, cores do material e flâmula na cor do dono ({F}).
MADEIRA, MADEIRA_ESC, TELHADO = '#b07c48', '#9a6a3c', '#6b4424'
PEDRA, PEDRA_ESC = '#d6ccb4', '#c2b69b'


def _castelo(formas, detalhes='', larg=7):
    """formas: lista de (elemento SVG, cor). O contorno grosso por trás junta tudo numa silhueta só."""
    contorno = ''.join(f for f, _ in formas)
    corpo = ''.join(f.replace('/>', f' fill="{c}"/>', 1) for f, c in formas)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-5 -5 110 110">'
            f'<g fill="{{K}}" stroke="{{K}}" stroke-width="{larg}" stroke-linejoin="round" stroke-linecap="round">{contorno}</g>'
            f'<g stroke="none">{corpo}</g>'
            f'<g fill="none" stroke="{{K}}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">{detalhes}</g></svg>')


_MASTRO = ('<rect x="48.6" y="-3" width="2.8" height="24"/>', '{K}')
_FLAMULA = ('<path d="M51,-3 L76,4 L51,11 Z"/>', '{F}')

CASTELOS = {
    0: _castelo([   # Paliçada de Madeira (Baronato)
        ('<path d="M6,92 L6,52 L11,44 L16,52 L16,92 Z"/>', MADEIRA),
        ('<path d="M17,92 L17,52 L22,44 L27,52 L27,92 Z"/>', MADEIRA_ESC),
        ('<path d="M28,92 L28,52 L33,44 L38,52 L38,92 Z"/>', MADEIRA),
        ('<path d="M62,92 L62,52 L67,44 L72,52 L72,92 Z"/>', MADEIRA),
        ('<path d="M73,92 L73,52 L78,44 L83,52 L83,92 Z"/>', MADEIRA_ESC),
        ('<path d="M84,92 L84,52 L89,44 L94,52 L94,92 Z"/>', MADEIRA),
        _MASTRO, _FLAMULA,
        ('<rect x="37" y="34" width="26" height="58"/>', MADEIRA_ESC),
        ('<path d="M32,36 L50,16 L68,36 Z"/>', TELHADO),
        ('<path d="M43,92 L43,76 Q50,68 57,76 L57,92 Z"/>', '{K}'),
    ], '<path d="M6,70 L38,70 M62,70 L94,70"/><path d="M16.5,53 L16.5,92 M27.5,53 L27.5,92 M72.5,53 L72.5,92 M83.5,53 L83.5,92"/>'
       '<path d="M45,46 L45,54 M55,46 L55,54"/>'),
    1: _castelo([   # Torre Normanda (Condado)
        _MASTRO, _FLAMULA,
        ('<path d="M24,92 L24,16 L34,16 L34,26 L45,26 L45,16 L55,16 L55,26 L66,26 L66,16 L76,16 L76,92 Z"/>', PEDRA),
        ('<path d="M24,92 L24,84 L76,84 L76,92 Z"/>', PEDRA_ESC),
        ('<path d="M43,92 L43,74 Q50,64 57,74 L57,92 Z"/>', '{K}'),
        ('<path d="M46,50 L46,42 Q50,36 54,42 L54,50 Z"/>', '{K}'),
    ], '<path d="M24,60 L76,60"/><path d="M33,26 L33,84 M67,26 L67,84"/>'),
    2: _castelo([   # Castelo de Pedra (Ducado)
        _MASTRO, _FLAMULA,
        ('<path d="M24,92 L24,46 L30,46 L30,52 L35,52 L35,46 L40,46 L40,92 Z"/>', PEDRA),
        ('<path d="M60,92 L60,46 L65,46 L65,52 L70,52 L70,46 L76,46 L76,92 Z"/>', PEDRA),
        ('<path d="M2,92 L2,22 L9,22 L9,29 L17,29 L17,22 L24,22 L24,92 Z"/>', PEDRA_ESC),
        ('<path d="M76,92 L76,22 L83,22 L83,29 L91,29 L91,22 L98,22 L98,92 Z"/>', PEDRA_ESC),
        ('<path d="M38,92 L38,20 L44,20 L44,27 L56,27 L56,20 L62,20 L62,92 Z"/>', PEDRA),
        ('<path d="M43,92 L43,72 Q50,62 57,72 L57,92 Z"/>', '{K}'),
    ], '<path d="M13,42 L13,54 M87,42 L87,54 M50,36 L50,48"/><path d="M45,80 L55,80 M45,86 L55,86"/>'),
}
NOMES_CASTELO = {0: 'Paliçada de Madeira', 1: 'Torre Normanda', 2: 'Castelo de Pedra'}


def castelo_svg(nivel, bandeira, tinta='#2b2118'):
    return CASTELOS[nivel].replace('{F}', bandeira).replace('{K}', tinta)


def castelo_embutido(nivel, x, y_base, tam, bandeira, tinta='#2b2118'):
    """Castelo com a base (chão) em y_base e centrado em x."""
    corpo = re.sub(r'^<svg[^>]*>|</svg>$', '', castelo_svg(nivel, bandeira, tinta))
    y0 = y_base - tam * 97 / 110
    return (f'<svg x="{x - tam / 2:.1f}" y="{y0:.1f}" width="{tam:.1f}" height="{tam:.1f}" viewBox="-5 -5 110 110" '
            f'overflow="visible">{corpo}</svg>')
