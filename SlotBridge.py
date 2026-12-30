import java.beans
import jmri
from jmri.jmrit.roster import Roster
from javax.swing import Timer

class EStopTrigger(java.beans.PropertyChangeListener):
    def __init__(self, tc):
        self.tc = tc
    def propertyChange(self, event):
        if str(event.getNewValue()) == "1":
            # Send LocoNet OPC_IDLE (0x85) -> Global DCC Emergency Stop without allocating any slots
            msg = jmri.jmrix.loconet.LocoNetMessage(2)
            msg.setOpCode(0x85)
            self.tc.sendLocoNetMessage(msg)
            event.getSource().setValue("0")

class PowerStateBridge(java.beans.PropertyChangeListener):
    def __init__(self, memMgr, pm):
        self.mem = memMgr.provideMemory("IMPOWER")
        self.pm = pm
        self.mem.setValue(str(pm.getPower()))
        pm.addPropertyChangeListener(self)

    def propertyChange(self, event):
        if str(event.getPropertyName()).lower() == "power":
            self.mem.setValue(str(self.pm.getPower()))

class FastLocoNetBridge(jmri.jmrix.loconet.LocoNetListener, jmri.jmrix.loconet.SlotListener):
    def __init__(self):
        self.memMgr = jmri.InstanceManager.getDefault(jmri.MemoryManager)
        memoList = jmri.InstanceManager.getList(jmri.jmrix.loconet.LocoNetSystemConnectionMemo)
        if memoList is None or memoList.size() == 0:
            print("FastLocoNetBridge: No LocoNet connection found, skipping slot bridge.")
            return
        memo = memoList.get(0)
        self.slotMgr = memo.getSlotManager()
        self.tc = memo.getLnTrafficController()
        self.stateByAddr = {}
        self.slotAddr = {}
        self.slotSpd = {}
        self.slotFwd = {}

        # Register IMESTOP trigger after self.memMgr and self.tc are initialized
        estopMem = self.memMgr.provideMemory("IMESTOP")
        estopMem.setValue("0")
        estopMem.addPropertyChangeListener(EStopTrigger(self.tc))

        pm = jmri.InstanceManager.getNullableDefault(jmri.PowerManager)
        if pm is not None:
            PowerStateBridge(self.memMgr, pm)

        # 1. Pre-create IMLOCO_<addr> memories for every roster entry
        for entry in Roster.getDefault().getAllEntries():
            addrStr = entry.getDccAddress()
            if addrStr:
                self.memMgr.provideMemory("IMLOCO_" + str(addrStr))

        # 2. Register listeners for slot table changes and raw LocoNet traffic
        self.slotMgr.addSlotListener(self)
        self.tc.addLocoNetListener(0xFF, self)

        # 3. Read any slots already cached in JMRI (DB150 has 22 slots: 1..22)
        for s in range(1, 23):
            slot = self.slotMgr.slot(s)
            if slot is not None and slot.locoAddr() > 0:
                self.notifyChangedSlot(slot)

        # 4. Pace OPC_RQ_SL_DATA (0xBB) queries across slots 1..22 to read command station state
        self.scanSlot = 1
        self.scanTimer = Timer(20, self.pollNextSlot)
        self.scanTimer.start()

    def pollNextSlot(self, event):
        if self.scanSlot >= 23:
            self.scanTimer.stop()
            return
        msg = jmri.jmrix.loconet.LocoNetMessage(4)
        msg.setOpCode(0xBB)
        msg.setElement(1, self.scanSlot & 0x7F)
        msg.setElement(2, 0x00)
        self.tc.sendLocoNetMessage(msg)
        self.scanSlot += 1

    def publish(self, addr, rawSpd, isFwd):
        if addr <= 0:
            return
        spd = 0.0 if rawSpd <= 1 else round((rawSpd - 1) / 126.0, 3)
        fwd = "1" if isFwd else "0"
        val = str(spd) + ":" + fwd
        if self.stateByAddr.get(addr) != val:
            self.stateByAddr[addr] = val
            self.memMgr.provideMemory("IMLOCO_" + str(addr)).setValue(val)

    def notifyChangedSlot(self, slot):
        slotNum = slot.getSlot()
        addr = slot.locoAddr()
        if addr > 0:
            self.slotAddr[slotNum] = addr
            if slotNum not in self.slotSpd:
                self.slotSpd[slotNum] = slot.speed()
            if slotNum not in self.slotFwd:
                self.slotFwd[slotNum] = slot.isForward()
            self.publish(addr, self.slotSpd[slotNum], self.slotFwd[slotNum])

    def message(self, msg):
        op = msg.getOpCode()
        # 0xE7 = OPC_SL_RD_DATA, 0xEF = OPC_WR_SL_DATA
        if (op == 0xE7 or op == 0xEF) and msg.getNumDataElements() >= 10:
            slotNum = msg.getElement(2) & 0x7F
            addr = (msg.getElement(4) & 0x7F) | ((msg.getElement(9) & 0x7F) << 7)
            rawSpd = msg.getElement(5) & 0x7F
            isFwd = ((msg.getElement(6) & 0x20) == 0)
            if addr > 0:
                self.slotAddr[slotNum] = addr
                self.slotSpd[slotNum] = rawSpd
                self.slotFwd[slotNum] = isFwd
                self.publish(addr, rawSpd, isFwd)
        # 0xA0 = OPC_LOCO_SPD
        elif op == 0xA0:
            slotNum = msg.getElement(1) & 0x7F
            rawSpd = msg.getElement(2) & 0x7F
            self.slotSpd[slotNum] = rawSpd
            addr = self.slotAddr.get(slotNum, 0)
            if addr <= 0:
                slot = self.slotMgr.slot(slotNum)
                if slot is not None:
                    addr = slot.locoAddr()
                    self.slotAddr[slotNum] = addr
            if addr > 0:
                isFwd = self.slotFwd.get(slotNum, True)
                self.publish(addr, rawSpd, isFwd)
        # 0xA1 = OPC_LOCO_DIRF
        elif op == 0xA1:
            slotNum = msg.getElement(1) & 0x7F
            isFwd = ((msg.getElement(2) & 0x20) == 0)
            self.slotFwd[slotNum] = isFwd
            addr = self.slotAddr.get(slotNum, 0)
            if addr <= 0:
                slot = self.slotMgr.slot(slotNum)
                if slot is not None:
                    addr = slot.locoAddr()
                    self.slotAddr[slotNum] = addr
            if addr > 0:
                rawSpd = self.slotSpd.get(slotNum, 0)
                self.publish(addr, rawSpd, isFwd)
        # 0x85 = OPC_IDLE (8), 0x83 = OPC_GPON (2), 0x82 = OPC_GPOFF (4)
        elif op == 0x85:
            self.memMgr.provideMemory("IMPOWER").setValue("8")
        elif op == 0x83:
            self.memMgr.provideMemory("IMPOWER").setValue("2")
        elif op == 0x82:
            self.memMgr.provideMemory("IMPOWER").setValue("4")

FastLocoNetBridge()
