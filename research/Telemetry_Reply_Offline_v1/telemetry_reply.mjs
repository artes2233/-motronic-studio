// Motronic 405 profile reply: offline host module, no transport or target integration.
const profile=Object.freeze({
  bosch_hardware:"0261200405",
  project_variant:"B25_AT_7951",
  stock_size_bytes:32768,
  stock_sha256:"57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822"
});
const fields=Object.freeze(["engine_rpm","coolant_temperature"]);
const version=1;
function response(mode,channels) {
  return Object.freeze({
    schema:"motronic405.telemetry_reply.host.v1",
    profile_contract_version:version,
    profile,
    mode,
    firmware_integrated:false,
    physical_scale_verified:false,
    channels:Object.freeze(channels)
  });
}
export function versionReply() {
  if (arguments.length!==0) throw new TypeError("VERSION_HAS_NO_ARGUMENTS");
  return response("OFFLINE_VERSION",[]);
}
export function syntheticRawReply(frame) {
  if (arguments.length!==1 || frame===null || typeof frame!=="object") {
    throw new TypeError("INVALID_TEST_FIXTURE");
  }
  const proto=Object.getPrototypeOf(frame);
  if (proto!==Object.prototype && proto!==null) throw new TypeError("INVALID_TEST_FIXTURE");
  const all=Object.getOwnPropertyDescriptors(frame);
  if (Reflect.ownKeys(all).length!==fields.length ||
      fields.some(id=>!Object.prototype.hasOwnProperty.call(all,id))) {
    throw new TypeError("UNEXPECTED_TEST_FIELDS");
  }
  return response("TEST_RAW",fields.map(id=>{
    const d=all[id];
    if (!Object.prototype.hasOwnProperty.call(d,"value") || !d.enumerable) {
      throw new TypeError("TEST_FIELDS_MUST_BE_DATA");
    }
    const raw=d.value;
    if (raw!==null && (!Number.isInteger(raw) || raw<0 || raw>65535)) {
      throw new TypeError("INVALID_TEST_RAW");
    }
    const value=raw===0?0:raw;
    return Object.freeze({id,unit:"RAW",value,quality:value===null?"MISSING":"SYNTHETIC"});
  }));
}
