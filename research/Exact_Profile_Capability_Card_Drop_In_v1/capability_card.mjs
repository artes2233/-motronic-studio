import { PINS } from './capability_card_data.mjs';

const deepFreeze = value => {
  if (value !== null && typeof value === 'object') {
    for (const child of Object.values(value)) deepFreeze(child);
    Object.freeze(value);
  }
  return value;
};
/** This is an immutable display projection, never an admission/command table. */
const proofs = deepFreeze(PINS);
const HEX = /^[0-9a-f]{64}$/;
const labels = {
  B25: 'Сток B25',
  LOCKED: 'RAMFIX4 LOCKED',
  ZERO_CAL_14400: 'ZERO CAL 14400',
  ZERO_CAL_2400: 'ZERO CAL 2400',
};
const STATE = {
  STUDIO_LONG_PASS: {
    title: 'Длинный сеанс из Studio пройден',
    detail: 'Штатная диагностика DME31 в изолированной ВМ. Данные показаны как архив, не как текущие.',
    tone: 'confirmed',
  },
  STANDALONE_LONG_PASS_STUDIO_PENDING: {
    title: 'Длинный сеанс пройден в отдельном раннере',
    detail: 'Длинный сеанс из Studio пока не подтверждён. Короткий сеанс из Studio подтверждён отдельно.',
    tone: 'limited',
  },
  STUDIO_SHORT_ONLY: {
    title: 'Подтверждён только короткий сеанс из Studio',
    detail: 'Длинный сеанс на этом образе не проверялся.',
    tone: 'limited',
  },
  STANDARD_DIAG_UNKNOWN: {
    title: 'Штатная диагностика DME31 не подтверждена',
    detail: 'Архивный AA55 и внутренние обращения CPU к картам не заменяют штатную диагностику или внешнее чтение.',
    tone: 'unknown',
  },
};
const MAP_ROWS = [
  ['EXTERNAL_MAP_READ', 'Внешнее чтение карт', null],
  ['APPLIED_EFFECT', 'Применение с наблюдаемым эффектом', 'Только одна ячейка F20A/F22C в отдельной локальной ВМ'],
  ['RESTORE', 'Возврат к исходному значению', 'Только F22C и интерполяция в ВМ; не весь ЭБУ или состояние двигателя'],
];
const EVIDENCE_LABELS = {
  STUDIO_LONG: 'Длинный сеанс из Studio',
  STUDIO_SHORT: 'Короткий сеанс из Studio',
  STANDALONE_LONG: 'Длинный сеанс отдельного раннера',
  VIRTUAL_SINGLE_CELL_ONLY: 'Опыт одной ячейки B25 в ВМ',
};

function displayContract(row) {
  return deepFreeze({
    ...row,
    current_live: false,
    external_io_enabled: false,
    device_actions_permitted: false,
    fast_enabled: false,
  });
}
const UNKNOWN = displayContract({
  status: 'UNKNOWN_IDENTITY',
  profile: null,
  rom_sha256: null,
  mask_sha256: null,
  studio_long: null,
  standalone_long: null,
  map_statuses: {
    EXTERNAL_MAP_READ: 'UNKNOWN',
    APPLIED_EFFECT: 'UNKNOWN',
    RESTORE: 'UNKNOWN',
  },
  evidence: [],
});
const records = new Map(proofs.profiles.map(r => [r.profile, displayContract(r)]));

/** Use exact profile ID + the two full digests; labels and result status are not identity. */
export function resolveCapabilityProfile(identity) {
  if (identity === null || typeof identity !== 'object') return UNKNOWN;
  let ownValues;
  try {
    ownValues = ['profile', 'rom_sha256', 'mask_sha256'].map(key => {
      const p = Object.getOwnPropertyDescriptor(identity, key);
      return p && Object.hasOwn(p, 'value') ? p.value : null;
    });
  } catch {
    return UNKNOWN;
  }
  const [profile, rom, mask] = ownValues;
  if (typeof profile !== 'string' || typeof rom !== 'string' || typeof mask !== 'string'
      || !HEX.test(rom) || !HEX.test(mask)) return UNKNOWN;
  const candidate = records.get(profile);
  return candidate && rom === candidate.rom_sha256 && mask === candidate.mask_sha256 ? candidate : UNKNOWN;
}

function el(d, name, klass, text) {
  const node = d.createElement(name);
  if (klass) node.className = klass;
  if (text !== undefined) node.textContent = String(text);
  return node;
}
function render(d, data) {
  const parts = [];
  const header = el(d, 'header', 'm31-cap-card__header');
  const titles = el(d, 'div');
  titles.append(el(d, 'p', 'm31-cap-card__eyebrow', 'Подтверждённые возможности'));
  titles.append(el(d, 'h2', 'm31-cap-card__title', data.profile ? labels[data.profile] : 'Точный профиль не выбран'));
  header.append(titles, el(d, 'span', 'm31-cap-card__tag', 'Архив · только чтение'));
  parts.push(header);

  const messages = el(d, 'div', 'm31-cap-card__messages');
  if (data.status === 'UNKNOWN_IDENTITY') {
    messages.dataset.tone = 'unknown';
    messages.append(el(d, 'strong', null, 'Доказательства не привязаны к выбранному образу'));
    messages.append(el(d, 'p', null, 'Нужны точное имя профиля, SHA-256 ROM и SHA-256 маски. Данные прежнего профиля не показаны.'));
    parts.push(messages);
    return parts;
  }

  const presentation = STATE[data.status];
  messages.dataset.tone = presentation.tone;
  messages.append(el(d, 'strong', null, presentation.title), el(d, 'p', null, presentation.detail));
  if (data.read_count !== null) {
    const stats = data.seconds_model === null
      ? 'ID, 1 ответ RPM и 1 ответ ОЖ · нативный CLOSE'
      : data.seconds_model + ' модельных с · 48 RPM и 48 ОЖ · нативный CLOSE';
    messages.append(el(d, 'p', 'm31-cap-card__stats', stats));
  }
  parts.push(messages);
  const rows = el(d, 'dl', 'm31-cap-card__grid');
  const row = (k, name, value) => {
    const item = el(d, 'div', 'm31-cap-card__row');
    item.dataset.capability = k;
    item.append(el(d, 'dt', null, name), el(d, 'dd', null, value));
    rows.append(item);
  };
  for (const [key, name, virtual] of MAP_ROWS) {
    row(key, name, data.map_statuses[key] === 'VERIFIED_ARCHIVED_VM_SINGLE_CELL' && virtual
      ? virtual : 'Не подтверждено');
  }
  row('FAST', 'FAST-логирование', data.profile === 'LOCKED'
    ? 'Есть архив AA55; действующий FAST-клиент не подтверждён'
    : 'Не подтверждено как действующая функция');
  parts.push(rows);
  parts.push(el(d, 'p', 'm31-cap-card__foot', 'Текущих данных нет. Физический ЭБУ не проверялся; карточка ничего не записывает.'));

  const details = el(d, 'details', 'm31-cap-card__sources');
  details.append(el(d, 'summary', null, 'Паспорт источников'));
  const ids = el(d, 'dl', 'm31-cap-card__ids');
  function id(container, key, raw) {
    container.append(el(d, 'dt', null, key), el(d, 'dd', 'm31-cap-card__mono', raw));
  }
  id(ids, 'SHA-256 ROM', data.rom_sha256);
  id(ids, 'SHA-256 маски', data.mask_sha256);
  details.append(ids);
  for (const e of data.evidence) {
    details.append(el(d, 'p', 'm31-cap-card__source-head', EVIDENCE_LABELS[e.role]));
    const link = el(d, 'dl', 'm31-cap-card__ids');
    id(link, 'Run ID', e.run_id);
    id(link, 'SHA-256 архива', e.archive_sha256);
    id(link, 'SHA-256 квитанции', e.receipt_sha256);
    details.append(link);
  }
  parts.push(details);
  return parts;
}

/** The host selector owns input/fire actions; this drop-in only renders the given selection. */
export function mountCapabilityCard(container) {
  const d = container?.ownerDocument;
  if (!d || typeof container.replaceChildren !== 'function') throw new TypeError('Capability card container required');
  const section = el(d, 'section', 'm31-cap-card');
  section.setAttribute('aria-label', 'Возможности выбранного профиля');
  const status = el(d, 'p', 'm31-cap-card__sr-only', '');
  status.setAttribute('role', 'status');
  status.setAttribute('aria-live', 'polite');
  const content = el(d, 'div', 'm31-cap-card__content');
  section.append(status, content);
  container.replaceChildren(section);
  function setProfile(identity) {
    const value = resolveCapabilityProfile(identity);
    // Replace all old rows, attribution and details for every selection.
    content.replaceChildren(...render(d, value));
    section.dataset.state = value.status;
    status.textContent = value.profile ? labels[value.profile] + ': ' + STATE[value.status].title : 'Точный профиль не определён';
    return value;
  }
  function clear() { return setProfile(null); }
  clear();
  return Object.freeze({setProfile, clear});
}

