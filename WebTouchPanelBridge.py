import java.beans
from java.lang import InterruptedException
from java.util.concurrent import LinkedBlockingQueue
import jmri
from jmri.jmrit.automat import AbstractAutomaton, AutomatSummary
from jmri.jmrit.roster import Roster
from javax.swing import Timer
import json
import os

class EStopTrigger(java.beans.PropertyChangeListener):
    def __init__(self, lnTc=None, onActivity=None):
        self.lnTc = lnTc
        self.onActivity = onActivity

    def propertyChange(self, event):
        if str(event.getNewValue()) == "1":
            try:
                if self.lnTc is not None:
                    # LocoNet: Send OPC_IDLE (0x85) -> Global DCC Emergency Stop without allocating any slots
                    msg = jmri.jmrix.loconet.LocoNetMessage(2)
                    msg.setOpCode(0x85)
                    self.lnTc.sendLocoNetMessage(msg)
                else:
                    # Generic DCC (DCC-EX, NCE, Lenz, SPROG, etc.)
                    cs = jmri.InstanceManager.getNullableDefault(jmri.CommandStation)
                    if cs is not None:
                        # NMRA DCC Broadcast Emergency Stop packet: Address 0x00, Cmd 0x71 (E-Stop), Checksum 0x71
                        estopPacket = [0x00, 0x71, 0x71]
                        cs.sendPacket(estopPacket, 3)
                    else:
                        # Fallback if CommandStation packet injection isn't supported
                        pm = jmri.InstanceManager.getNullableDefault(jmri.PowerManager)
                        if pm is not None:
                            pm.setPower(jmri.PowerManager.OFF)
                if self.onActivity is not None:
                    self.onActivity()
            except Exception as e:
                print("EStopTrigger error:", e)
            finally:
                event.getSource().setValue("0")

class PowerStateBridge(java.beans.PropertyChangeListener):
    def __init__(self, memMgr, pm, onActivity=None):
        self.mem = memMgr.provideMemory("IMPOWER")
        self.pm = pm
        self.onActivity = onActivity
        self.mem.setValue(str(pm.getPower()))
        pm.addPropertyChangeListener(self)

    def propertyChange(self, event):
        if str(event.getPropertyName()).lower() == "power":
            self.mem.setValue(str(self.pm.getPower()))
            if self.onActivity is not None:
                self.onActivity()

    def dispose(self):
        if self.pm is not None:
            self.pm.removePropertyChangeListener(self)

class ConsistBridge(java.beans.PropertyChangeListener, jmri.ConsistListListener):
    def __init__(self, memMgr, onActivity=None):
        self.memMgr = memMgr
        self.onActivity = onActivity
        self.cm = jmri.InstanceManager.getNullableDefault(jmri.ConsistManager)
        self.stateMem = memMgr.provideMemory("IMCONSISTS")
        self.cmdMem = memMgr.provideMemory("IMCONSIST_CMD")
        self.cmdMem.setValue("")
        self.cmdMem.addPropertyChangeListener(self)

        if self.cm is not None:
            try:
                cf = jmri.jmrit.consisttool.ConsistFile()
                path = cf.findFile()
                if path:
                    cf.readFile(path)
            except Exception as e:
                print("ConsistBridge readFile note:", e)
            self.cm.addConsistListListener(self)

        self.publishConsists()

    def dispose(self):
        if self.cmdMem is not None:
            self.cmdMem.removePropertyChangeListener(self)
        if self.cm is not None:
            self.cm.removeConsistListListener(self)

    def writeCleanConsistFile(self):
        if self.cm is None:
            return
        try:
            cf = jmri.jmrit.consisttool.ConsistFile()
            cList = self.cm.getConsistList()
            # JMRI's ConsistFile.writeFile() skips writing if cList is empty, so remove stale file first
            xmlPath = cf.defaultConsistFilename()
            if xmlPath and os.path.exists(xmlPath):
                os.remove(xmlPath)
            if cList is not None and cList.size() > 0:
                cf.writeFile(cList)
        except Exception as e:
            print("ConsistBridge writeCleanConsistFile error:", e)

    def notifyConsistListChanged(self):
        def delayedPublish(evt):
            self.publishConsists()
            if self.onActivity is not None:
                self.onActivity()
        tmr = Timer(250, delayedPublish)
        tmr.setRepeats(False)
        tmr.start()

    def publishConsists(self):
        if self.cm is None:
            self.stateMem.setValue("[]")
            return
        out = []
        for addr in list(self.cm.getConsistList()):
            consist = self.cm.getConsist(addr)
            if consist is None:
                continue
            members = []
            for locoAddr in list(consist.getConsistList()):
                isNormal = consist.getLocoDirection(locoAddr)
                members.append({
                    "address": str(locoAddr.getNumber()),
                    "reverse": (not isNormal)
                })
            if len(members) >= 2:
                out.append({
                    "id": str(consist.getConsistID() or ("MU-" + str(addr.getNumber()))),
                    "leadAddress": str(addr.getNumber()),
                    "members": members
                })
        self.stateMem.setValue(json.dumps(out))

    def propertyChange(self, event):
        raw = str(event.getNewValue() or "").strip()
        if not raw or self.cm is None:
            return
        try:
            cmd = json.loads(raw)
            action = cmd.get("action")
            if action == "create":
                members = cmd.get("members", [])
                if len(members) >= 2:
                    leadNum = int(members[0]["address"])
                    leadAddr = jmri.DccLocoAddress(leadNum, leadNum >= 128)
                    consist = self.cm.getConsist(leadAddr)
                    consist.setConsistType(jmri.Consist.ADVANCED_CONSIST)
                    cid = str(cmd.get("id") or ("MU-" + str(leadNum)))
                    consist.setConsistID(cid)
                    for m in members:
                        mNum = int(m["address"])
                        mAddr = jmri.DccLocoAddress(mNum, mNum >= 128)
                        # restore() adds to JMRI Consist Tool & consist.xml without acquiring a throttle
                        consist.restore(mAddr, not bool(m.get("reverse", False)))
                    self.writeCleanConsistFile()
            elif action == "remove_loco":
                remAddrStr = str(cmd.get("address") or "").strip()
                targetId = str(cmd.get("id") or "").strip()
                if remAddrStr:
                    remNum = int(remAddrStr)
                    for addr in list(self.cm.getConsistList()):
                        c = self.cm.getConsist(addr)
                        if c is None:
                            continue
                        cId = str(c.getConsistID() or ("MU-" + str(addr.getNumber())))
                        if targetId and cId != targetId:
                            continue
                        memberAddrs = list(c.getConsistList())
                        if any(a.getNumber() == remNum for a in memberAddrs):
                            remaining = [
                                (a, c.getLocoDirection(a))
                                for a in memberAddrs
                                if a.getNumber() != remNum
                            ]
                            c.dispose()
                            self.cm.delConsist(addr)
                            if len(remaining) >= 2:
                                newLeadAddr = remaining[0][0]
                                newConsist = self.cm.getConsist(newLeadAddr)
                                newConsist.setConsistType(jmri.Consist.ADVANCED_CONSIST)
                                newConsist.setConsistID(cId)
                                for mAddrObj, isNorm in remaining:
                                    newConsist.restore(mAddrObj, isNorm)
                            self.writeCleanConsistFile()
                            break
            self.publishConsists()
            if self.onActivity is not None:
                self.onActivity()
        except Exception as e:
            print("ConsistBridge error:", e)

class LocoNetSlotFollower(jmri.jmrix.loconet.LocoNetListener, jmri.jmrix.loconet.SlotListener):
    def __init__(self, memMgr, memo, onActivity=None):
        self.memMgr = memMgr
        self.onActivity = onActivity
        self.slotMgr = memo.getSlotManager()
        self.tc = memo.getLnTrafficController()
        self.stateByAddr = {}
        self.slotAddr = {}
        self.slotSpd = {}
        self.slotFwd = {}

        # Register listeners for slot table changes and raw LocoNet traffic
        self.slotMgr.addSlotListener(self)
        self.tc.addLocoNetListener(0xFF, self)

        # Read any slots already cached in JMRI (DB150 has 22 slots: 1..22)
        for s in range(1, 23):
            slot = self.slotMgr.slot(s)
            if slot is not None and slot.locoAddr() > 0:
                self.notifyChangedSlot(slot)

        # Pace OPC_RQ_SL_DATA (0xBB) queries across slots 1..22 to read command station state
        self.scanSlot = 1
        self.scanTimer = Timer(20, self.pollNextSlot)
        self.scanTimer.start()

    def dispose(self):
        if self.scanTimer is not None:
            self.scanTimer.stop()
        if self.slotMgr is not None:
            self.slotMgr.removeSlotListener(self)
        if self.tc is not None:
            self.tc.removeLocoNetListener(0xFF, self)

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
            if self.onActivity is not None:
                self.onActivity()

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
            if self.onActivity is not None:
                self.onActivity()
        elif op == 0x83:
            self.memMgr.provideMemory("IMPOWER").setValue("2")
            if self.onActivity is not None:
                self.onActivity()
        elif op == 0x82:
            self.memMgr.provideMemory("IMPOWER").setValue("4")
            if self.onActivity is not None:
                self.onActivity()

class WebTouchPanelBridge(AbstractAutomaton):
    def init(self):
        self.memMgr = jmri.InstanceManager.getDefault(jmri.MemoryManager)
        self.eventQueue = LinkedBlockingQueue()
        self.cleanedUp = False
        self.estopMem = None
        self.estopTrigger = None
        self.powerBridge = None
        self.consistBridge = None
        self.lnFollower = None

        # 1. Pre-create IMLOCO_<addr> memories for every roster entry (works on all DCC systems)
        for entry in Roster.getDefault().getAllEntries():
            addrStr = entry.getDccAddress()
            if addrStr:
                self.memMgr.provideMemory("IMLOCO_" + str(addrStr))

        # 2. Check for an active LocoNet connection
        lnTc = None
        lnMemo = None
        memoList = jmri.InstanceManager.getList(jmri.jmrix.loconet.LocoNetSystemConnectionMemo)
        if memoList is not None and memoList.size() > 0:
            lnMemo = memoList.get(0)
            lnTc = lnMemo.getLnTrafficController()

        # 3. Register universal IMESTOP trigger (uses OPC_IDLE on LocoNet, DCC broadcast packet otherwise)
        self.estopMem = self.memMgr.provideMemory("IMESTOP")
        self.estopMem.setValue("0")
        self.estopTrigger = EStopTrigger(lnTc, self.notifyActivity)
        self.estopMem.addPropertyChangeListener(self.estopTrigger)

        # 4. Register universal PowerStateBridge
        pm = jmri.InstanceManager.getNullableDefault(jmri.PowerManager)
        if pm is not None:
            self.powerBridge = PowerStateBridge(self.memMgr, pm, self.notifyActivity)

        # 5. Register universal ConsistBridge
        self.consistBridge = ConsistBridge(self.memMgr, self.notifyActivity)

        # 6. Start LocoNet slot/throttle follower only when LocoNet is present
        if lnMemo is not None:
            self.lnFollower = LocoNetSlotFollower(self.memMgr, lnMemo, self.notifyActivity)
            print("WebTouchPanelBridge: Started with LocoNet slot follower.")
        else:
            print("WebTouchPanelBridge: Started in generic DCC mode (no LocoNet connection).")

    def notifyActivity(self):
        # Offer a token only if the queue is empty so simultaneous bursts coalesce into one cycle
        if self.eventQueue.isEmpty():
            self.eventQueue.offer(True)

    def handle(self):
        try:
            self.eventQueue.take()
            self.eventQueue.clear()
            return self.isRunning()
        except InterruptedException:
            self.cleanup()
            return False
        except Exception as e:
            print("WebTouchPanelBridge handle error:", e)
            self.cleanup()
            return False

    def stop(self):
        self.cleanup()
        AbstractAutomaton.stop(self)

    def cleanup(self):
        if self.cleanedUp:
            return
        self.cleanedUp = True
        if self.estopMem is not None and self.estopTrigger is not None:
            self.estopMem.removePropertyChangeListener(self.estopTrigger)
        if self.powerBridge is not None:
            self.powerBridge.dispose()
        if self.consistBridge is not None:
            self.consistBridge.dispose()
        if self.lnFollower is not None:
            self.lnFollower.dispose()
        print("WebTouchPanelBridge: Stopped and cleaned up listeners.")

# Stop any previously running WebTouchPanelBridge instance before starting a new one
summary = AutomatSummary.instance()
for i in range(summary.length() - 1, -1, -1):
    existing = summary.get(i)
    if existing is not None and existing.getName() == "WebTouchPanelBridge":
        existing.stop()

bridge = WebTouchPanelBridge()
bridge.setName("WebTouchPanelBridge")
bridge.start()
