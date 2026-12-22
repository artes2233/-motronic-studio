// Generically renders a trusted local manifest. No job names, wire protocol,
// device access or external data are supplied by this source file.
const categories = Object.freeze({
  JOINT_VM: 'Проверено в общей виртуальной сессии',
  ISOLATED_VM: 'Проверено отдельно в VM',
  METADATA_ONLY: 'Только описание',
  LIFECYCLE_ONLY: 'Только открытие/закрытие сеанса',
  BLOCKED_PROFILE: 'Недоступно для этой прошивки',
  NOT_ADMITTED: 'Не допущено к чтению в этом профиле',
  DISABLED_STATE_CHANGE: 'Отключено: меняет состояние',
});

// manifest and inventory must both come from a trusted, pinned local profile.
// Match against independent exact inventory, not just a size or user-sent IDs.
export function createDiagnosticStatusAdapter(manifest, inventory, profile) {
  const allowedKeys = Object.keys(categories);
  const isId = id => typeof id === 'string' && /^[A-Za-z0-9_-]+$/.test(id);
  if (!Array.isArray(inventory) || !inventory.length || !inventory.every(isId) ||
      new Set(inventory).size !== inventory.length ||
      !Array.isArray(manifest) || manifest.length !== inventory.length) throw new Error('invalid inventory');
  const expected = new Set(inventory), byId = new Map();
  for (const row of manifest) {
    if (!expected.delete(row?.id) || !allowedKeys.includes(row.status)) throw new Error('invalid manifest row');
    byId.set(row.id, Object.freeze({id:row.id,status:row.status,label:categories[row.status]}));
  }
  if (expected.size) throw new Error('incomplete manifest');
  const pins = {profile:profile?.profile,romSha256:profile?.romSha256,maskSha256:profile?.maskSha256};
  if (!isId(pins.profile) || ![pins.romSha256,pins.maskSha256].every(s => typeof s === 'string' && /^[a-f0-9]{64}$/.test(s))) throw new Error('invalid profile');

  const rows = Object.freeze([...byId.values()]);
  const matches = s => s?.mode === 'virtual' && s.profile === pins.profile &&
    s.romSha256 === pins.romSha256 && s.maskSha256 === pins.maskSha256;
  function canOfferNamedRead(id, session, nativeAllowlist) {
    return matches(session) && session.open === true &&
      byId.get(id)?.status === 'JOINT_VM' &&
      Array.isArray(nativeAllowlist) && nativeAllowlist.includes(id);
  }
  function statusRow(id, session, nativeAllowlist) {
    const row = byId.get(id);
    const status = !row ? 'UNKNOWN_JOB' : !matches(session) ? 'UNVERIFIED_PROFILE' : row.status;
    const label = !row ? 'Неизвестная функция' : status === 'UNVERIFIED_PROFILE' ?
      'Для выбранного профиля не подтверждено' : row.label;
    return {id,status,label,canOfferNamedRead:canOfferNamedRead(id,session,nativeAllowlist),value:null};
  }
  return Object.freeze({rows,canOfferNamedRead,statusRow});
}
