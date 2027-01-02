#!/usr/bin/env python3
"""Independent documented GPIO contract and literal synthetic PPC bus test.

No MS45 firmware is executed using MPIOSM. The existing strict ROM prefix
test independently proves that the real image still stops at unknown GPIO.
"""
import unittest

from mpiosm import ALL, DR, DDR, TPCR, KnownBits, MPIOSM, Silicon, Unavailable, observe_halfword
from unicorn import Uc, UC_ARCH_PPC, UC_MODE_PPC32, UC_MODE_BIG_ENDIAN
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_INVALID
from unicorn.ppc_const import UC_CPU_PPC32_603, UC_PPC_REG_3, UC_PPC_REG_4, UC_PPC_REG_5, UC_PPC_REG_PC
import unicorn


class GPIOTests(unittest.TestCase):
    def test_reset_unknown_and_all_input(self):
        port = MPIOSM()
        self.assertEqual(port.read16(DDR), 0)
        self.assertEqual(port.read16(TPCR), 0)
        self.assertEqual(port.gpio_mask, ALL)
        self.assertEqual(port.drive_mask, 0)
        self.assertEqual(port.read_bits(DR), KnownBits(0, 0))
        with self.assertRaises(Unavailable):
            port.read16(DR)
        port.write16(DDR, ALL)  # uninitialized data latch
        self.assertEqual(port.drive_mask, ALL)
        self.assertEqual(port.drive, KnownBits(0, 0))

    def test_direction_data_latch_and_pad_observation_are_distinct(self):
        port = MPIOSM()
        port.write16(DR, 0x5a5a)
        self.assertEqual(port.drive_mask, 0)
        port.write16(DDR, 0x00ff)
        self.assertEqual(port.drive_mask, 0x00ff)
        self.assertEqual(port.drive, KnownBits(0x005a, 0x00ff))
        with self.assertRaises(Unavailable):
            port.read16(DR)
        # Deliberately disagree with the output latch: actual observed pad
        # determines readback, not our model's drive request.
        port.observe_pads(KnownBits(0xa55a ^ 0x0001, ALL), port.observation_epoch)
        self.assertEqual(port.read16(DR), 0xa55b)
        self.assertEqual(port.drive.value, 0x005a)

    def test_every_physical_bit_direction_and_input(self):
        for n in range(16):
            port = MPIOSM()
            bit = 1 << n
            port.write16(DR, bit)
            port.write16(DDR, bit)
            self.assertEqual(port.drive, KnownBits(bit, bit))
            port.observe_pads(KnownBits(bit, ALL), port.observation_epoch)
            self.assertEqual(port.read16(DR), bit)
            port.observe_pads(KnownBits(0, ALL), port.observation_epoch)
            self.assertEqual(port.read16(DR), 0)

    def test_four_mux_modes_exact_groups(self):
        # Indep. literal expectations from D0-2 / D3-4 mapping.
        for mux, gpio in [(0, 0xffff), (1, 0xffe7), (2, 0xfff8), (3, 0xffe0)]:
            port = MPIOSM(Silicon.K62N_OR_LATER_CONDITIONAL)
            port.write16(DR, ALL)
            port.write16(DDR, ALL)
            port.write16(TPCR, mux)
            self.assertEqual(port.read16(TPCR), mux)
            self.assertEqual(port.gpio_mask, gpio)
            self.assertEqual(port.drive_mask, gpio)
            self.assertEqual(port.drive, KnownBits(gpio, gpio))
            port.observe_pads(KnownBits(ALL, ALL), port.observation_epoch)
            self.assertEqual(port.read_bits(DR), KnownBits(gpio, gpio))
            if mux:
                with self.assertRaises(Unavailable):
                    port.read16(DR)
            else:
                self.assertEqual(port.read16(DR), ALL)

    def test_unknown_maskset_refuses_erratum_split_modes(self):
        port = MPIOSM()
        for mux in (1, 2):
            revision = port.revision
            with self.assertRaises(Unavailable):
                port.write16(TPCR, mux)
            self.assertEqual(port.revision, revision)
            self.assertEqual(port.read16(TPCR), 0)
        port.write16(TPCR, 3)
        self.assertEqual(port.gpio_mask, 0xffe0)
        port.write16(TPCR, 0)
        self.assertEqual(port.gpio_mask, ALL)

    def test_partial_observation_is_not_zero(self):
        port = MPIOSM()
        port.observe_pads(KnownBits(0x8000, 0x8001), port.observation_epoch)
        self.assertEqual(port.read_bits(DR), KnownBits(0x8000, 0x8001))
        with self.assertRaises(Unavailable):
            port.read16(DR)
        port.observe_pads(KnownBits(0, ALL), port.observation_epoch)
        self.assertEqual(port.read16(DR), 0)

    def test_write_and_reset_reject_stale_observation(self):
        port = MPIOSM()
        for addr in [DR, DDR, TPCR]:
            epoch = port.observation_epoch
            port.observe_pads(KnownBits(0, ALL), epoch)
            port.write16(addr, 3 if addr == TPCR else 1)
            with self.assertRaises(Unavailable):
                port.observe_pads(KnownBits(0, ALL), epoch)
            with self.assertRaises(Unavailable):
                port.read16(DR)
        epoch = port.observation_epoch
        port.reset()
        with self.assertRaises(Unavailable):
            port.observe_pads(KnownBits(0, ALL), epoch)
        self.assertEqual(port.drive_mask, 0)
        self.assertEqual(port.read16(DDR), 0)
        self.assertEqual(port.read16(TPCR), 0)

    def test_reject_foreign_instance_at_same_revision(self):
        port, other = MPIOSM(), MPIOSM()
        self.assertEqual(port.revision, other.revision)
        with self.assertRaises(Unavailable):
            port.observe_pads(KnownBits(0, ALL), other.observation_epoch)
        self.assertEqual(port.read_bits(DR), KnownBits(0, 0))

    def test_captured_read_intent_expires_after_new_observation_or_state(self):
        port = MPIOSM()
        port.observe_pads(KnownBits(0, ALL), port.observation_epoch)
        prior = observe_halfword(port, DR)
        self.assertEqual(prior.require_complete(), 0)
        port.observe_pads(KnownBits(1, ALL), port.observation_epoch)
        with self.assertRaises(Unavailable):
            prior.require_complete()
        with self.assertRaises(Unavailable):
            prior.report()
        current = observe_halfword(port, DR)
        self.assertEqual(current.require_complete(), 1)
        port.write16(DDR, 1)
        with self.assertRaises(Unavailable):
            current.require_complete()
        with self.assertRaises(Unavailable):
            observe_halfword(port, DR).require_complete()

    def test_reject_unsupported_without_mutation(self):
        port = MPIOSM()
        port.observe_pads(KnownBits(0, ALL), port.observation_epoch)
        revision = port.revision
        for addr, width in [(DR + 1, 2), (DR, 1), (DDR, 4), (DR + 4, 2), (TPCR + 2, 2)]:
            with self.assertRaises(Unavailable):
                port.read16(addr, width)
            with self.assertRaises(Unavailable):
                port.write16(addr, 0, width)
        for value in (4, 0x8000, ALL):
            with self.assertRaises(Unavailable):
                port.write16(TPCR, value)
        for value in (-1, 65536, True):
            with self.assertRaises(ValueError):
                port.write16(DR, value)
        with self.assertRaises(ValueError):
            KnownBits(1, 0)
        self.assertEqual(port.revision, revision)
        self.assertEqual(port.read16(DR), 0)
        self.assertEqual(port.read16(TPCR), 0)
        self.assertEqual(port.read16(DDR), 0)

    def test_synthetic_powerpc603_bus_halfwords(self):
        # Literal D-form instructions supplied by this test, no ROM input.
        # 0xb0640000 = sth r3,0(r4); 0xa0a40000 = lhz r5,0(r4)
        self.assertEqual(unicorn.__version__, "2.1.4")
        uc = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
        uc.ctl_set_cpu_model(UC_CPU_PPC32_603)
        uc.mem_map(0x1000, 0x1000)
        uc.mem_write(0x1000, bytes.fromhex("b0640000a0a40000"))
        uc.mem_map(DR & ~0xfff, 0x1000)
        reads, writes, unexpected = [], [], []
        uc.hook_add(UC_HOOK_MEM_READ, lambda _, a, addr, size, v, u: reads.append((addr, size)))
        uc.hook_add(UC_HOOK_MEM_WRITE, lambda _, a, addr, size, v, u: writes.append((addr, size, v)))
        def invalid(_, a, addr, size, v, u):
            unexpected.append((addr, size))
            return False
        uc.hook_add(UC_HOOK_MEM_INVALID, invalid)
        port = MPIOSM()
        accepted = 0

        def write(addr, value):
            nonlocal accepted
            reads.clear(); writes.clear()
            port.write16(addr, value)
            uc.reg_write(UC_PPC_REG_3, value)
            uc.reg_write(UC_PPC_REG_4, addr)
            uc.emu_start(0x1000, 0, count=1)
            self.assertEqual(uc.reg_read(UC_PPC_REG_PC), 0x1004)
            self.assertEqual(writes, [(addr, 2, value)])
            self.assertEqual(reads, [])
            self.assertEqual(bytes(uc.mem_read(addr, 2)), value.to_bytes(2, "big"))
            self.assertEqual(unexpected, [])
            accepted += 1

        def read(addr, expected):
            nonlocal accepted
            reads.clear(); writes.clear()
            actual = observe_halfword(port, addr).require_complete()  # same boundary observer, no unknown data
            self.assertEqual(actual, expected)  # independent fixture expectation
            uc.mem_write(addr, actual.to_bytes(2, "big"))
            uc.reg_write(UC_PPC_REG_4, addr)
            uc.emu_start(0x1004, 0, count=1)
            self.assertEqual(uc.reg_read(UC_PPC_REG_PC), 0x1008)
            self.assertEqual(reads, [(addr, 2)])
            self.assertEqual(writes, [])
            self.assertEqual(uc.reg_read(UC_PPC_REG_5), expected)
            self.assertEqual(unexpected, [])
            accepted += 1

        read(DDR, 0)
        read(TPCR, 0)
        write(DR, 0x5a5a)
        write(DDR, 0x00ff)
        read(DDR, 0x00ff)
        port.observe_pads(KnownBits(0xa55b, ALL), port.observation_epoch)
        read(DR, 0xa55b)
        write(TPCR, 3)
        read(TPCR, 3)
        port.observe_pads(KnownBits(0xffff, ALL), port.observation_epoch)
        # Model cannot supply alternate-function data. No execution.
        reads.clear(); writes.clear()
        with self.assertRaises(Unavailable):
            read(DR, 0)
        self.assertEqual(reads, [])
        self.assertEqual(writes, [])
        self.assertEqual(accepted, 8)
        self.assertEqual(unexpected, [])
        print("PASS 8 synthetic PPC603 halfword accesses, alternate DR rejected before CPU")


if __name__ == "__main__":
    unittest.main(verbosity=2)
