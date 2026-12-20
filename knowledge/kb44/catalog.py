"""Motronic 405 KB44. Archived catalog labels retain their original verification status."""
from typing import NamedTuple

SQLITE_SHA256 = "d95cf9e9c768a7a85798f5c9a89ca834870e6270599c196945c62e8862577909"


class Calibration(NamedTuple):
    map_id: int
    source_id: int
    name: str
    header_cpu: int
    body_cpu: int
    nx: int
    ny: int
    record_kind: str
    structural_status: str
    semantic_status: str


class RamObservation(NamedTuple):
    source_id: int
    address_text: str
    description: str
    size_text: str
    formula: str
    status: str


def calibrations_EA00():
    """KB44 entries with CPU headers in 0xEA00..0xEA7F."""
    return (
        Calibration(-1, 2, 'K_ti', 0xEA16, 0xEA16, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27160, 2, 'Порог C5.6', 0xEA18, 0xEA18, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27162, 2, 'Минимум 44D8', 0xEA1A, 0xEA1A, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27164, 2, 'База 44DE', 0xEA1C, 0xEA1C, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27166, 2, 'Таймер 44E4', 0xEA1E, 0xEA1E, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27168, 2, 'Задержка 44E6', 0xEA20, 0xEA20, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27170, 2, 'Верх адаптации', 0xEA22, 0xEA22, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27172, 2, 'Низ адаптации', 0xEA24, 0xEA24, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27174, 2, 'R8C для C2.0', 0xEA26, 0xEA26, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27176, 2, 'Развилка R8C', 0xEA28, 0xEA28, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27178, 2, 'R8C для C2.2', 0xEA2A, 0xEA2A, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27209, 2, 'Верх CD', 0xEA49, 0xEA49, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27210, 2, 'Верх D2', 0xEA4A, 0xEA4A, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27211, 2, 'Граница D2', 0xEA4B, 0xEA4B, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27212, 2, 'Граница CD', 0xEA4C, 0xEA4C, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27234, 2, 'Выбор 4662', 0xEA62, 0xEA62, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27243, 2, 'Нагрузка пуска', 0xEA6B, 0xEA6B, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_EA80():
    """KB44 entries with CPU headers in 0xEA80..0xEAFF."""
    return (
        Calibration(-27327, 2, 'Проверка 4642', 0xEABF, 0xEABF, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27328, 2, 'Проверка CD', 0xEAC0, 0xEAC0, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27329, 2, 'Порог D4 A', 0xEAC1, 0xEAC1, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27330, 2, 'Порог D4 B', 0xEAC2, 0xEAC2, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27331, 2, 'Гистерезис D4', 0xEAC3, 0xEAC3, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27332, 2, 'Порог C0.6', 0xEAC4, 0xEAC4, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27333, 2, 'Окно 4643 • верх', 0xEAC5, 0xEAC5, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27334, 2, 'Окно 4643 • низ', 0xEAC6, 0xEAC6, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27335, 2, 'Таймер C1.0 A', 0xEAC7, 0xEAC7, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27336, 2, 'Таймер C1.0 B', 0xEAC8, 0xEAC8, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27337, 2, 'Гистерезис A7.6', 0xEAC9, 0xEAC9, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27338, 2, 'Шаг 410E', 0xEACA, 0xEACA, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27339, 2, 'Шаг 4114', 0xEACB, 0xEACB, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27340, 2, 'Счётчик 4302', 0xEACC, 0xEACC, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27341, 2, 'D2 для C2.1', 0xEACD, 0xEACD, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27342, 2, 'D2 для C2.2 • низ', 0xEACE, 0xEACE, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27343, 2, 'D2 для C2.2 • верх', 0xEACF, 0xEACF, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27344, 2, 'CD для C2.0', 0xEAD0, 0xEAD0, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27345, 2, 'CD для C2.2', 0xEAD1, 0xEAD1, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27346, 2, 'D4 • блокировка', 0xEAD2, 0xEAD2, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27347, 2, 'D0 • блокировка', 0xEAD3, 0xEAD3, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27348, 2, 'Верх R51', 0xEAD4, 0xEAD4, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27349, 2, 'Низ R51', 0xEAD5, 0xEAD5, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27352, 2, 'Подстановка 46D0', 0xEAD8, 0xEAD8, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_EB80():
    """KB44 entries with CPU headers in 0xEB80..0xEBFF."""
    return (
        Calibration(-3, 2, 'Максимум 457C', 0xEBB4, 0xEBB4, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-2, 2, 'Минимум 457C', 0xEBB6, 0xEBB6, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27576, 2, 'Коэффициент 46C6', 0xEBB8, 0xEBB8, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27578, 2, 'Запасная пара', 0xEBBA, 0xEBBA, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27580, 2, 'Счётчик 4554', 0xEBBC, 0xEBBC, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27584, 2, 'Верх 44E0 B', 0xEBC0, 0xEBC0, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27586, 2, 'Минимум 44DE', 0xEBC2, 0xEBC2, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27588, 2, 'Верх 44E0 A', 0xEBC4, 0xEBC4, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27604, 2, 'Задержка 46C6', 0xEBD4, 0xEBD4, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(-27605, 2, 'Разделитель CD', 0xEBD5, 0xEBD5, 1, 1, 'scalar_not_in_structural_directory', 'scalar_static_reference_verified_not_structural_map', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_EE80():
    """KB44 entries with CPU headers in 0xEE80..0xEEFF."""
    return (
        Calibration(1, 2, 'Входы D0 / D4', 0xEEFC, 0xEF0D, 15, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_EF00():
    """KB44 entries with CPU headers in 0xEF00..0xEF7F."""
    return (
        Calibration(2, 2, 'Порог CD 9738', 0xEF1C, 0xEF21, 3, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(3, 2, 'Порог CD 9772', 0xEF24, 0xEF2A, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(4, 2, 'Порог CD 97AB', 0xEF2E, 0xEF32, 2, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(5, 2, 'Запись 4498', 0xEF34, 0xEF3E, 8, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(6, 2, 'Запись 449A', 0xEF46, 0xEF50, 8, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(7, 2, 'Смещение 44D6', 0xEF58, 0xEF5D, 3, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(8, 2, 'Предел 44D2', 0xEF60, 0xEF66, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(9, 2, 'Задержка форсунок', 0xEF6A, 0xEF71, 5, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(10, 2, '4662 • B6.1 = 0', 0xEF76, 0xEF84, 4, 6, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_EF80():
    """KB44 entries with CPU headers in 0xEF80..0xEFFF."""
    return (
        Calibration(11, 2, '4662 • 4642 ≤ порог', 0xEF9C, 0xEFA4, 6, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(12, 2, '4662 • 4642 > порог', 0xEFAA, 0xEFB2, 6, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(13, 2, 'Ветка 9673', 0xEFB8, 0xEFC4, 4, 4, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(14, 2, 'Множитель 983C', 0xEFD4, 0xEFE5, 8, 5, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F000():
    """KB44 entries with CPU headers in 0xF000..0xF07F."""
    return (
        Calibration(15, 2, 'Ветка 9954', 0xF00D, 0xF015, 6, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(16, 2, 'Ветка 995D', 0xF01B, 0xF022, 5, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(17, 2, 'Множитель 9986', 0xF027, 0xF033, 4, 4, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(18, 2, 'Множитель 9963', 0xF043, 0xF053, 6, 6, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(19, 2, 'Ветка 9972', 0xF077, 0xF07F, 6, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F080():
    """KB44 entries with CPU headers in 0xF080..0xF0FF."""
    return (
        Calibration(20, 2, 'Ветка 9986 A', 0xF085, 0xF08B, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(21, 2, 'Ветка 9986 B', 0xF08F, 0xF095, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(22, 2, 'Множитель 99E2', 0xF099, 0xF0A1, 6, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(23, 2, 'Сумма 9A19', 0xF0A7, 0xF0AD, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(24, 2, 'Сумма 9A19', 0xF0B1, 0xF0B7, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(25, 2, '9A55 • B6.1 = 1', 0xF0BB, 0xF0C8, 6, 3, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(26, 2, '9A55 • B6.0 = 1', 0xF0DA, 0xF0EC, 16, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(27, 2, '9A55 • B6.0 = 0', 0xF0FC, 0xF11C, 16, 12, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F180():
    """KB44 entries with CPU headers in 0xF180..0xF1FF."""
    return (
        Calibration(28, 2, 'Множитель 9861', 0xF1DC, 0xF1E2, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(29, 2, 'Множитель 9877', 0xF1E6, 0xF1EB, 3, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(30, 2, '9887 / 98D9', 0xF1EE, 0xF1F3, 3, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(31, 2, 'Множитель 98C3', 0xF1F6, 0xF1FC, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F200():
    """KB44 entries with CPU headers in 0xF200..0xF27F."""
    return (
        Calibration(32, 2, 'Множитель 98E9', 0xF200, 0xF206, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(33, 2, 'Alpha-N', 0xF20A, 0xF21B, 6, 7, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(34, 2, 'Значение 4665', 0xF245, 0xF251, 4, 4, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(35, 2, 'Значение 4666', 0xF261, 0xF268, 5, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(36, 2, 'Множитель 96ED', 0xF26D, 0xF279, 4, 4, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F280():
    """KB44 entries with CPU headers in 0xF280..0xF2FF."""
    return (
        Calibration(37, 2, 'Множитель 96ED', 0xF289, 0xF28F, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(38, 2, 'Значение 46D6', 0xF293, 0xF29F, 4, 4, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(39, 2, 'Значение 46D5', 0xF2AF, 0xF2BB, 4, 4, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(40, 2, 'Сумма A1E7', 0xF2CB, 0xF2D1, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(41, 2, 'Сумма A1E7', 0xF2D5, 0xF2DB, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(42, 2, 'Значение 46DD', 0xF2DF, 0xF2E5, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(43, 2, 'Значение 46DE', 0xF2E9, 0xF2EF, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(44, 2, 'Значение 46DA', 0xF2F3, 0xF2F9, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(45, 2, 'Значение 46DB', 0xF2FD, 0xF303, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F300():
    """KB44 entries with CPU headers in 0xF300..0xF37F."""
    return (
        Calibration(46, 2, 'Смещение 445C', 0xF307, 0xF30D, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(47, 2, 'Ветка A2A6', 0xF311, 0xF316, 3, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(48, 2, 'Пуск A2D0', 0xF319, 0xF31E, 3, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(49, 2, 'Ветка A2EF', 0xF321, 0xF327, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(50, 2, 'Поправка A323', 0xF32B, 0xF332, 5, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(51, 2, 'Ветка A300', 0xF337, 0xF33F, 6, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(52, 2, 'Поправка A323', 0xF345, 0xF34C, 5, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(53, 2, 'Ветка A2DF', 0xF351, 0xF357, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(54, 2, 'Множитель A323', 0xF35B, 0xF36B, 6, 6, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F380():
    """KB44 entries with CPU headers in 0xF380..0xF3FF."""
    return (
        Calibration(55, 2, 'Ветка BB.4 = 0', 0xF38F, 0xF399, 8, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(56, 2, 'Ветка BB.4 = 1', 0xF3A1, 0xF3A7, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(57, 2, 'Ветка B6.0 = 1', 0xF3AB, 0xF3C5, 16, 6, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F400():
    """KB44 entries with CPU headers in 0xF400..0xF47F."""
    return (
        Calibration(58, 2, 'Ветка B6.0 = 0', 0xF425, 0xF445, 16, 12, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F500():
    """KB44 entries with CPU headers in 0xF500..0xF57F."""
    return (
        Calibration(59, 2, 'Множитель 4623', 0xF505, 0xF510, 3, 4, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(60, 2, 'Расчёт 4623', 0xF51C, 0xF531, 12, 5, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(61, 2, 'Расчёт 4623', 0xF56D, 0xF57F, 16, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F580():
    """KB44 entries with CPU headers in 0xF580..0xF5FF."""
    return (
        Calibration(62, 2, 'Значение 445A', 0xF58F, 0xF5A6, 12, 7, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(63, 2, 'Ветка B7AB', 0xF5FA, 0xF602, 6, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F600():
    """KB44 entries with CPU headers in 0xF600..0xF67F."""
    return (
        Calibration(64, 2, 'Ветка B79B', 0xF608, 0xF618, 6, 6, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(65, 2, 'Ветка B7A2', 0xF63C, 0xF644, 6, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(66, 2, 'Ветка B7C6', 0xF64A, 0xF652, 6, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(67, 2, 'Пуск 8EBC', 0xF658, 0xF65E, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(68, 2, 'Сравнение 47B0', 0xF662, 0xF669, 5, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(69, 2, 'Накопитель 47AE', 0xF66E, 0xF675, 5, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(70, 2, 'УДК · шаг 4652', 0xF67A, 0xF68A, 6, 6, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F680():
    """KB44 entries with CPU headers in 0xF680..0xF6FF."""
    return (
        Calibration(71, 2, 'УДК · скачок 4653', 0xF6AE, 0xF6BC, 4, 6, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(72, 2, 'УДК · вычет 4654', 0xF6D4, 0xF6E2, 4, 6, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(73, 2, 'УДК · задержка 464D', 0xF6FA, 0xF708, 4, 6, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F700():
    """KB44 entries with CPU headers in 0xF700..0xF77F."""
    return (
        Calibration(74, 2, 'УДК · порог 4650', 0xF720, 0xF728, 6, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(75, 2, 'УДК · порог 4651', 0xF72E, 0xF734, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(76, 2, 'Порог A7.6', 0xF738, 0xF73E, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(77, 2, 'Ветка R9E.4 = 0', 0xF742, 0xF748, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(78, 2, 'Ветка R9E.4 = 1', 0xF74C, 0xF752, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(79, 2, 'Инициал. 44F4', 0xF756, 0xF766, 6, 6, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F780():
    """KB44 entries with CPU headers in 0xF780..0xF7FF."""
    return (
        Calibration(80, 2, 'Инициал. 44F4', 0xF78A, 0xF798, 4, 6, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(81, 2, 'Сумма 44F4', 0xF7B0, 0xF7B6, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(82, 2, 'Сумма 44F4', 0xF7BA, 0xF7C0, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(83, 2, 'Расчёт 44F6', 0xF7C4, 0xF7CA, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(84, 2, 'Значение 4656', 0xF7CE, 0xF7D6, 6, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(85, 2, 'Предел 44FA', 0xF7DC, 0xF7E8, 10, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(86, 2, 'Расчёт RAA', 0xF7F2, 0xF7F8, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(87, 2, 'Сравнение 465A', 0xF7FC, 0xF802, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F800():
    """KB44 entries with CPU headers in 0xF800..0xF87F."""
    return (
        Calibration(88, 2, 'Выбор D389', 0xF806, 0xF80C, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(89, 2, 'Выбор D389', 0xF810, 0xF816, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(90, 2, 'Пуск D37D', 0xF81A, 0xF820, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(91, 2, 'Ветка D39C', 0xF824, 0xF82A, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(92, 2, 'Порог C0.1', 0xF82E, 0xF834, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(93, 2, 'Значение 46D0', 0xF838, 0xF84C, 8, 8, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def calibrations_F880():
    """KB44 entries with CPU headers in 0xF880..0xF8FF."""
    return (
        Calibration(94, 2, 'Порог 46CF.4', 0xF88C, 0xF894, 6, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(95, 2, 'Расчёт 4669', 0xF89A, 0xF8A0, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(96, 2, 'Расчёт 4668', 0xF8A4, 0xF8AA, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(97, 2, 'Расчёт 4507', 0xF8AE, 0xF8B4, 4, 1, 'structural_descriptor', 'descriptor_and_raw_axes_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(98, 2, 'Значение 4622', 0xF8B8, 0xF8BF, 5, 1, 'structural_descriptor', 'descriptor_and_full_raw_interpolation_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
        Calibration(99, 2, 'Пара 4526/28', 0xF8C4, 0xF8CA, 4, 1, 'structural_descriptor', 'descriptor_and_full_raw_interpolation_verified', 'PHYSICAL_LABEL_AND_UNITS_UNVERIFIED'),
    )


def ram_observations():
    """KB44 RAM observations with the archived formulas and verification status."""
    return (
        RamObservation(1, '`0x00CD`', 'Обороты для осей карт', '1 Б', '`X * 40` об/мин (макс. `255`)', 'documented_unverified'),
        RamObservation(147, '`0x00D0`', 'D0: raw code from 463C via EEFC; IAT-side attribution documented, physical channel/scale UNKNOWN', '1 byte', 'High byte of EEFC Q8.8; possible fallback 144; quality 4005.1; no verified °C formula', 'VERIFIED_ARCHIVED_VM_RAW_ONLY'),
        RamObservation(103, '`0x00D2`', 'D2: filtered digital load axis, not physical injection time', '1 byte', 'BEB9: (WORD[44CE] div 50) & 255 when BA.4 update gate; physical ms UNKNOWN', 'VERIFIED_ARCHIVED_VM_RAW_ONLY'),
        RamObservation(103, '`0x00D3`', 'D3: current digital load axis, distinct from D2', '1 byte', 'BEC4: (WORD[44D0] div 50) & 255 when BA.4 update gate; physical scale UNKNOWN', 'VERIFIED_ARCHIVED_VM_RAW_ONLY'),
        RamObservation(147, '`0x00D4`', 'D4: raw code from 463D via EEFC; ECT-side attribution documented, physical channel/scale UNKNOWN', '1 byte', 'High byte of EEFC Q8.8; possible fallback D0 or 217; quality 4005.0; no verified °C formula', 'VERIFIED_ARCHIVED_VM_RAW_ONLY'),
        RamObservation(1, '`0x00D5`', 'Напряжение бортсети', '1 Б', '`~0.068 В/ед.`', 'documented_unverified'),
        RamObservation(1, '`0x00CB`', 'Положение дросселя (TPS)', '1 Б', '`X * 0.5625 %`', 'documented_unverified'),
        RamObservation(1, '`0x00C8` (`rC8`)', 'Итоговый УОЗ (`0xD31F`, с учётом `0x4306`; `0x00AE` — промежуточный тайминг HSO)', '1 Б', '`X * 0.75 - 22.5 °`', 'documented_unverified'),
        RamObservation(1, '`0x00D9`', 'Фаза окончания впрыска (`1267357951`)', '1 Б', '`1 ед. = 3° ПКВ` (ползуба `60-2`), `0..239`', 'documented_unverified'),
        RamObservation(47, '0x4006', 'bit2 native MAF fault gate; R27 is distinct register', '1 Б', '0: WORD457C; 1: WORD44CC', 'VERIFIED_ARCHIVED_TRACE'),
        RamObservation(144, '`0x4472`', '4472: inverse elapsed capture interval raw word; not verified physical RPM', '2 bytes', '8B83/DE84: min(65535,2000000/R92 integer quotient) on valid observed inputs; E052/E05B long path uses different extended numerator/denominator; physical scale UNKNOWN', 'VERIFIED_ARCHIVED_VM_RAW_ONLY'),
        RamObservation(47, '`0x44CC`', 'Fallback source (digital)', '2 Б', '(25*R49*WORD4472/WORD[R68+0x16] truncated + BYTE465B) mod 65536; no physical scale', 'VERIFIED_ARCHIVED_TRACE'),
        RamObservation(103, '`0x44CE` / `0x44D0`', '44CE filtered digital load / 44D0 current digital load; physical units UNKNOWN', '2 bytes', '44D0 E28F: min(WORD44D2, floor(2*R8C*WORD[R68+0x16]/WORD4472)) for valid inputs (source 47); 44CE E2E8 state filter with BYTE4661 remainder and BYTE4662 weight; direct/init branches exist (source 103)', 'VERIFIED_ARCHIVED_VM_RAW_ONLY'),
        RamObservation(91, '`0x44D8`', '16-bit digital word transferred as two duplicated bytes to 0x6040; physical Ti attribution not established', '2 Б', 'BYTE[44D8]+256*BYTE[44D9]; no physical scale', 'VERIFIED_ARCHIVED_TRACE'),
        RamObservation(1, '`0x44D4`', 'Промежуточная мантисса `Ti` (в паре с экспонентой `0x464A`, `0x9B9A` / `0x9AE3` с `0x4304`)', '2 Б', 'Промежуточный расчёт', 'documented_unverified'),
        RamObservation(1, '`0x44EA`', 'Лямбда-интегратор', '2 Б', '`0x8000 = 1.0`', 'documented_unverified'),
        RamObservation(47, '`0x457C`', 'Averaged ADC0 LUT output', '2 Б', 'Raw value; physical scale UNKNOWN', 'VERIFIED_ARCHIVED_TRACE'),
        RamObservation(17, '465B', 'Unsigned additive field in 44CC calculation (digital); physical role UNKNOWN', '1 byte', 'LDBZE at C34E', 'VERIFIED_BYTES; native tests archived'),
        RamObservation(47, '0x44D0', 'Digital load publication', '2 bytes', 'min(44D2, floor(2*R8C*WORD[R68+0x16]/WORD4472)); physical scale UNKNOWN', 'VERIFIED_ARCHIVED_TRACE'),
    )


CALIBRATIONS = (
    *calibrations_EA00(),
    *calibrations_EA80(),
    *calibrations_EB80(),
    *calibrations_EE80(),
    *calibrations_EF00(),
    *calibrations_EF80(),
    *calibrations_F000(),
    *calibrations_F080(),
    *calibrations_F180(),
    *calibrations_F200(),
    *calibrations_F280(),
    *calibrations_F300(),
    *calibrations_F380(),
    *calibrations_F400(),
    *calibrations_F500(),
    *calibrations_F580(),
    *calibrations_F600(),
    *calibrations_F680(),
    *calibrations_F700(),
    *calibrations_F780(),
    *calibrations_F800(),
    *calibrations_F880(),
)
RAM = ram_observations()
