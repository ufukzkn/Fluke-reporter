"""Açık veri seti sınıflarını bizim sınıf listesine eşler.

Değer:
  '<sınıf>'  → bizim sınıfa dönüştür
  'ignore'   → nesne var ama bizim sınıfa güvenle eşlenemiyor; eğitimde alanı griyle örtülür
  None       → arka plan sayılır (kablo, ray vb.); kutu atılır
"""

OURS = ['mcb', 'rcd', 'mccb', 'acb', 'contactor', 'overload_relay', 'mpcb', 'relay',
        'special_relay', 'plc', 'vfd', 'soft_starter', 'psu', 'transformer', 'fuse',
        'switch_disconnector', 'terminal_block', 'busbar', 'capacitor', 'reactive_relay',
        'fan', 'brake_resistor', 'socket', 'current_transformer', 'unknown']

PUBLIC = {
    'electrical_devices': {
        'Active-Harmonic-Filters': 'ignore', 'Air-Circuit-Breakers': 'acb', 'Bus-Bar': 'busbar',
        # Contactors: kutular sıra halinde grup (medyan kenar %26, bizde %7) → ignore
        'Capacitors': 'capacitor', 'Contactors': 'ignore', 'Fuses': 'fuse', 'MCB': 'mcb',
        'Panel-Fans': 'fan', 'Phase-Reactor': 'ignore', 'Power-Cable': None,
    },
    'lions': {
        '1P MCB': 'mcb', '2P MCB': 'mcb', '3P MCB': 'mcb', '4P MCB': 'mcb',
        '1P RCCB': 'rcd', '3P RCCB': 'rcd',
        '2P MCCB': 'mccb', '3P MCCB': 'mccb', '4P MCCB': 'mccb',
        '3P ACB': 'acb', '4P ACB': 'acb',
        '3P Isolater': 'switch_disconnector', '4P ATS': 'switch_disconnector',
        'Busbar': 'busbar', 'Busduct Joint': 'busbar', 'Connector Joint': 'busbar',
        'Fuse': 'fuse', 'Terminal Block': 'terminal_block',
        'LC1 D25': 'contactor', 'LC1 D32': 'contactor', 'LC1D95': 'contactor', 'VC1A Contactor': 'contactor',
        'Power Meter': 'reactive_relay', 'TOU': 'reactive_relay',
        'HAGER HR 288': 'ignore', 'HR 522': 'ignore', 'SVN127': 'ignore',
    },
    'merge_components': {
        'MERLIN_GERIN_MULTI9': 'mcb', 'S191': 'mcb',
        'SIEMENS_sirius': 'contactor', 'SiemensSirius': 'contactor',
        'TelemecaniqueGZ1_M04': 'mpcb', 'RITTAL SK3110': 'ignore',  # termostat, fan değil
        'COBI- SP100': 'ignore', 'F-GC16': 'ignore', 'FAEL_S303': 'ignore', 'Moeller': 'contactor',  # Moeller Z-SCH tesisat kontaktörü
        'switch': 'ignore', 'emergencyStop': 'ignore',
        'blueConnector': None, 'dinTS35': None,
    },
}
