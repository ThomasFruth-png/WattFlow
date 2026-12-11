"""Simulate hardware and ownership transitions; no network or device."""
import asyncio
from dataclasses import replace
import unittest
from homeassistant.exceptions import HomeAssistantError
from custom_components.elwa_ueberschuss.active import LiveWriter
from custom_components.elwa_ueberschuss.regler import Inputs, Sample, Settings


def frame(grid=-900, heater=0, b1=0,b3=0,ready=True,age=0):
    return Inputs(Sample(grid,0),Sample(heater,0),Sample(b1,age),Sample(b3,0),ready)


class LiveTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.writes=[]
        self.clear=True
        self.config=True
        self.fail=False
        self.now=0
        async def send(w):
            self.writes.append(w)
            if self.fail:
                raise TimeoutError
        self.w = LiveWriter(Settings(),send,lambda:self.clear,lambda:self.config,500,clock=lambda:self.now)

    async def arm(self):
        await self.w.arm(frame(),Sample(0,0))
        self.assertEqual(self.writes, [])

    async def warm(self, start=0, end=45):
        h=0
        for t in range(start,end+1,3):
            await self.w.tick(t,frame(h-900,h),Sample(h,0))
            h=self.writes[-1]
        return h

    async def test_preview_never_writes_including_shutdown(self):
        await self.w.tick(0,frame(),Sample(0,0))
        await self.w.stop()
        self.assertEqual(self.writes,[])

    async def test_handover_requires_off_and_zero(self):
        self.clear=False
        with self.assertRaises(HomeAssistantError): await self.arm()
        self.clear=True
        with self.assertRaises(HomeAssistantError):
            await self.w.arm(frame(),Sample(100,0))
        with self.assertRaises(HomeAssistantError):
            await self.w.arm(frame(heater=400),Sample(0,0))
        self.config=False
        with self.assertRaises(HomeAssistantError): await self.arm()
        self.assertEqual(self.writes,[])

    async def test_cap_discharge_cloud_and_no_hidden_second_battery(self):
        await self.arm()
        self.assertEqual(await self.warm(),500)
        await self.w.tick(48,frame(grid=300,heater=500,b1=-250,b3=350),Sample(500,0))
        self.assertEqual(self.writes[-1],0)
        self.assertTrue(self.w.active)
        self.assertEqual(max(self.writes),500)

    async def test_readback_pending_prevents_rise_and_ends_on_timeout(self):
        await self.arm()
        for t in range(0,25,3):
            await self.w.tick(t,frame(),Sample(0,0))
        self.assertEqual(max(self.writes),75)
        self.assertEqual(self.writes[-1],0)
        self.assertFalse(self.w.active)

    async def test_meter_invalid_disarms_and_does_not_restart(self):
        await self.arm()
        await self.warm()
        await self.w.tick(46,frame(age=20),Sample(500,0))
        self.assertEqual(self.writes[-1],0)
        self.assertFalse(self.w.active)
        count=len(self.writes)
        await self.w.tick(47,frame(),Sample(0,0))
        self.assertEqual(len(self.writes),count)

    async def test_regular_safety_stop_does_not_require_manual_rearm(self):
        await self.arm()
        await self.warm()
        await self.w.tick(48,frame(ready=False),Sample(500,0))
        self.assertEqual(self.writes[-1],0)
        self.assertTrue(self.w.active)

    async def test_old_writer_wakes_never_compete(self):
        await self.arm()
        await self.warm()
        prev=list(self.writes)
        self.clear=False
        await self.w.tick(46,frame(),Sample(500,0))
        self.assertFalse(self.w.active)
        self.assertEqual(self.writes,prev)
        self.assertEqual(self.w.stop_status,"ownership_lost")
        self.assertTrue(self.w.fault)

    async def test_stop_tries_zero_no_automatic_resume(self):
        await self.arm()
        await self.warm()
        await self.w.stop()
        self.assertFalse(self.w.active)
        self.assertEqual(self.writes[-1],0)

    async def test_broken_service_tries_zero_and_disarms(self):
        await self.arm()
        self.fail=True
        await self.w.tick(0,frame(),Sample(0,0))
        self.assertFalse(self.w.active)
        self.assertEqual(self.writes,[0,0])
        self.assertEqual(self.w.stop_status,"unconfirmed")
        self.assertIn("nicht bestätigt",self.w.reason)

    async def test_manual_requires_full_handover_and_explicit_start(self):
        for power,duration in ((501, 1), (99, 1), (250, 31), (250, 0), (250.5, 1)):
            with self.assertRaises(HomeAssistantError):
                await self.w.start_manual(0, frame(), Sample(0,0), power, duration)
        self.clear=False
        with self.assertRaises(HomeAssistantError):
            await self.w.start_manual(0, frame(), Sample(0,0), 250, 15)
        self.clear=True
        with self.assertRaises(HomeAssistantError):
            await self.w.start_manual(0, frame(), Sample(50,0), 250, 15)
        await self.w.start_manual(0, frame(), Sample(0,0), 250, 15)
        self.assertEqual(self.writes, [])
        self.assertTrue(self.w.active)
        self.assertEqual(self.w.manual_until, 900)
        with self.assertRaises(HomeAssistantError):
            await self.w.arm(frame(), Sample(0,0))

    async def test_manual_ceiling_uses_actual_surplus_and_expires_to_off(self):
        await self.w.start_manual(0, frame(), Sample(0,0), 250, 1)
        self.assertEqual(await self.warm(end=45), 250)
        await self.w.tick(48, frame(grid=400,heater=250,b1=-400,b3=400), Sample(250,0))
        self.assertEqual(self.writes[-1], 0)
        self.assertTrue(self.w.active)
        await self.w.tick(51, frame(ready=False), Sample(0,0))
        self.assertEqual(self.writes[-1], 0)
        await self.w.tick(54, frame(), Sample(0,0))
        await self.w.tick(57, frame(), Sample(0,0))
        await self.w.tick(60, frame(), Sample(0,0))
        self.assertEqual(self.writes[-1], 0)
        self.assertFalse(self.w.active)
        self.assertFalse(self.w.fault)
        self.assertIsNone(self.w.manual_until)
        self.assertIn("abgelaufen", self.w.reason)
        n=len(self.writes)
        await self.w.tick(63, frame(), Sample(0,0))
        self.assertEqual(len(self.writes), n)

    async def test_manual_stop_does_not_stop_automatic(self):
        await self.arm()
        await self.w.stop_manual()
        self.assertTrue(self.w.active)
        self.assertEqual(self.writes, [])
        with self.assertRaises(HomeAssistantError):
            await self.w.start_manual(0, frame(), Sample(0,0), 250, 1)

    async def test_manual_invalid_input_disarms_and_latches_fault(self):
        await self.w.start_manual(0, frame(), Sample(0,0), 250, 1)
        self.assertEqual(await self.warm(end=45), 250)
        await self.w.tick(48, frame(age=15), Sample(250,0))
        self.assertEqual(self.writes[-1],0)
        self.assertFalse(self.w.active)
        self.assertTrue(self.w.fault)
        self.assertIsNone(self.w.manual_until)

    async def test_confirmation_is_only_new_register_zero_not_actual_heat(self):
        await self.arm()
        await self.warm()
        self.now = 46
        await self.w.stop()
        self.assertEqual(self.w.stop_status, "pending")
        count = len(self.writes)
        # A previous sampled zero cannot confirm the command.
        await self.w.tick(47, frame(heater=500), Sample(0, 1))
        self.assertEqual(self.w.stop_status, "pending")
        await self.w.tick(48, frame(heater=500), Sample(0, .1))
        self.assertEqual(self.w.stop_status, "confirmed")
        self.assertFalse(self.w.active)
        await self.w.stop()
        await self.w.tick(60, frame(), Sample(0, 0))
        self.assertEqual(len(self.writes), count)

    async def test_unacknowledged_stop_does_not_restore_live(self):
        await self.arm()
        await self.warm()
        self.now = 46
        await self.w.stop()
        self.assertEqual(self.w.stop_status, "pending")
        count = len(self.writes)
        await self.w.tick(58, frame(heater=500), Sample(500, 0))
        self.assertEqual(self.w.stop_status, "unconfirmed")
        self.assertTrue(self.w.fault)
        await self.w.tick(59, frame(), Sample(0, 0))
        self.assertFalse(self.w.active)
        self.assertEqual(len(self.writes), count)
        with self.assertRaises(HomeAssistantError):
            await self.w.arm(frame(), Sample(500, 0))
        await self.w.arm(frame(), Sample(0, 0))
        self.assertTrue(self.w.active)
        self.assertFalse(self.w.fault)
        self.assertIsNone(self.w.stop_status)

    async def test_stale_grid_or_setpoint_zero_while_exclusive(self):
        await self.arm()
        await self.warm()
        # A stale meter or missing echo cannot permit a continued keep-alive.
        await self.w.tick(46, replace(frame(heater=500), grid=Sample(-450, 4)), Sample(500, 0))
        self.assertEqual(self.writes[-1], 0)
        self.assertEqual(self.w.stop_status, "pending")
        self.assertTrue(self.w.fault)
        await self.w.tick(47, frame(), Sample(0, .2))
        self.assertEqual(self.w.stop_status, "confirmed")
        self.assertTrue(self.w.fault)
        self.assertFalse(self.w.active)
        await self.w.arm(frame(), Sample(0,0))
        await self.w.tick(48, frame(), Sample(0, 13))
        self.assertFalse(self.w.active)
        self.assertEqual(self.w.stop_status, "pending")
        await self.w.tick(60, frame(), Sample(None, float("inf")))
        self.assertEqual(self.w.stop_status, "unconfirmed")

    async def test_ownership_loss_during_off_never_competes(self):
        await self.arm()
        await self.warm()
        before=list(self.writes)
        self.clear = False
        await self.w.stop()
        self.assertEqual(self.writes, before)
        self.assertEqual(self.w.stop_status, "ownership_lost")
        self.assertFalse(self.w.active)
        self.clear = True
        await self.w.tick(55, frame(), Sample(0, 0))
        self.assertEqual(self.writes, before)

    async def test_stop_serializes_with_in_flight_keepalive(self):
        await self.arm()
        await self.warm()
        sent_pending = asyncio.Event()
        end = asyncio.Event()

        async def send(w):
            self.writes.append(w)
            if w > 0:
                sent_pending.set()
                await end.wait()

        self.w.send = send
        loop = asyncio.create_task(self.w.tick(48, frame(grid=-400,heater=500), Sample(500,0)))
        await asyncio.wait_for(sent_pending.wait(), timeout=1)
        self.now = 48.5
        off = asyncio.create_task(self.w.stop())
        await asyncio.sleep(0)
        self.assertFalse(off.done())
        end.set()
        await asyncio.wait_for(asyncio.gather(loop, off),timeout=1)
        self.assertEqual(self.writes[-2:], [500,0])
        self.assertFalse(self.w.active)


if __name__=="__main__":
    unittest.main()
