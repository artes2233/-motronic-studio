"""Pinned exact public archive source identities and profile association."""
REF="771d3a02f169a09d5be160cbc56563faf6f9aeec"
INPUTS={
 "1429924 - EU 318ti Compact - fullread.bin":"7548921b1a714ce4eacc2c290f49807a07504daa3590755fd972d66fce3dfb1f",
 "1439322 - EU m5.2 - fullread.bin":"19b41b242d06b37c02afe789bd33407da08c86150bceac993c3e254ffdcbad69",
 "1430342 - USA z3 1.9L - fullread.bin":"20698906f7e56833e95459c43a99c2f9c6e92f61335a099b19549ece74fcc672",
}
PROFILE_BY_NAME = {"1429924":"m52_34", "1439322":"m52_40", "1430342":"m52_23"}
PROFILE_SHA = {PROFILE_BY_NAME[name.split()[0]]: digest for name, digest in INPUTS.items()}
