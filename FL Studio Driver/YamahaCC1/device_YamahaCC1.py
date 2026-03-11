# name=Yamaha CC1
# url=
# supportedDevices=CC1
# version 2026.3.2

from typing import TYPE_CHECKING
import patterns
import mixer
import device
import transport
import arrangement
import general
import launchMapPages
import playlist
import ui
import channels

if TYPE_CHECKING:
	import fl_classes
else:
	fl_classes = "fl_classes"

import midi
import utils
import time

# Debug CFG
DEBUG_MIDI_PACKETS = False
DEBUG_PRINTING = False

# HW CFG
HW_FADER_SYNC_MIN_PERIOD_SEC = 0.1
HW_MULTICLICK_INTERVAL_SEC = 0.4
HW_FADER_DOUBLECLICK_MSB_LENIENCY = 1
HW_BUTTON_REPEAT_INTERVAL_SEC = 0.05
HW_BUTTON_REPEAT_DELAY_SEC = 0.4
HW_PAN_STEP = 0.02
HW_FADER_UNITY_VOLTS = 0.745
HW_FADER_MAX_VOLTS = 0.998
HW_FADER_MIN_VOLTS = 0.0

# SW CFG
SW_FADER_UNITY_VOLTS = 0.8
SW_FADER_MAX_VOLTS = 1.0
SW_FADER_MIN_VOLTS = 0.0

# CC Controller consts
CC_FADER_MSB = 0
CC_JOG_WHEEL = 13
CC_BUS_CHOICE = 15
CC_FADER_LSB = 32
CC_BUS_VAL_UPDATE = 47
CC_PAN_KNOB = 64

# CC Controller Value Consts
CCV_PAN_CCW = 1
CCV_PAN_CW = 65
CCV_JOG_CCW = 1
CCV_JOG_CW = 65

# CC Bus Parameter Value Consts
CCV_FADER_TOUCH_PRESS = 64
CCV_FADER_TOUCH_RELEASE = 0
CCV_JOG_PRESS = 65
CCV_JOG_RELEASE = 1
CCV_CH_SEL_LEFT_PRESS = 64
CCV_CH_SEL_LEFT_RELEASE = 0
CCV_CH_SEL_RIGHT_PRESS = 66
CCV_CH_SEL_RIGHT_RELEASE = 2
CCV_TRANSPORT_LOOP_PRESS = 67
CCV_TRANSPORT_LOOP_RELEASE = 3
CCV_TRANSPORT_STOP_PRESS = 67
CCV_TRANSPORT_STOP_RELEASE = 3
CCV_TRANSPORT_PLAY_PRESS = 68
CCV_TRANSPORT_PLAY_RELEASE = 4
CCV_TRANSPORT_REC_PRESS = 69
CCV_TRANSPORT_REC_RELEASE = 5
CCV_WRITE_AUTOMATION_PRESS = 66
CCV_WRITE_AUTOMATION_RELEASE = 2
CCV_AI_PRESS = 69
CCV_AI_RELEASE = 5
CCV_LOCK_PRESS = 70
CCV_LOCK_RELEASE = 6
CCV_MUTE_PRESS = 66
CCV_MUTE_RELEASE = 2
CCV_SOLO_PRESS = 67
CCV_SOLO_RELEASE = 3
CCV_ARM_PRESS = 71
CCV_ARM_RELEASE = 7
CCV_PAN_PRESS = 66
CCV_PAN_RELEASE = 2

# Bus Choice Value Consts
CCV_BUS_CHOICE_FADER_TOUCH_MUTE_SOLO_ARM_JOG = 0
CCV_BUS_CHOICE_CH_SEL = 10
CCV_BUS_CHOICE_PAN = 11
CCV_BUS_CHOICE_AI_LOCK = 13
CCV_BUS_CHOICE_TRANSPORT_PLAY_STOP_REC = 14
CCV_BUS_CHOICE_TRANSPORT_LOOP = 15
CCV_BUS_CHOICE_WRITE_AUTOMATION = 25

# LED Addresses (zone, port)
LED_JOG = (0x00, 0x01)  # LED bugged
LED_MUTE = (0x00, 0x02)
LED_SOLO = (0x00, 0x03)
LED_WRITE_AUTOMATION = (0x00, 0x04)
LED_CH_LEFT = (0x0A, 0x00)  # LED bugged
LED_CH_RIGHT = (0x0A, 0x02)  # LED bugged
LED_READ_AUTOMATION = (0x00, 0x0C)  # LED bugged
LED_ARM = (0x00, 0x07)
LED_AI = (0x0D, 0x05)
LED_LOCK = (0x0D, 0x06)
LED_LOOP = (0x0F, 0x03)
LED_STOP = (0x0E, 0x03)
LED_PLAY = (0x0E, 0x04)
LED_REC = (0x0E, 0x05)

# Fader modes
FADER_MODE_FADER = 0
FADER_MODE_MOD_WHEEL = 1


def debugprint(d):
	if DEBUG_PRINTING:
		print(d)

class TYamahaCC1():
	def __init__(self):
		# Vars for button hold state and multiclick tiemrs
		self.fader_held = False
		self.fader_multiclick_start_time = 0
		self.ch_select_left_held = False
		self.ch_select_right_held = False
		self.ch_select_time_pressed = 0
		self.pan_held = False
		self.pan_multiclick_start_time = 0
		self.pan_multiclick_count = 0
		
		# Current scaled fader midi byte values
		self.fader_msb = 0
		self.fader_lsb = 0

		# Scaled fader midi bytes after last fader release (to ignore multiclicks if fader moves too much)
		self.last_input_fader_msb = 0

		# Queued HW fader position command to avoid thrashing motor too much
		self.last_hw_fader_sync_time_sec = 0
		self.pending_hw_fader_sync_sw_volts = None

		# Other state
		self.fader_mode = FADER_MODE_FADER
		self.jog2_selected = False
		self.dirty_mixer_tracks = set()
		self.bus_choice = None
		self.ready = False

		self.SyncHardwareFader()
		self.SyncTransportLEDs()

	def OnInit(self):
		pass

	def OnDeInit(self):
		self.SetLEDState(LED_MUTE, False)
		self.SetLEDState(LED_SOLO, False)
		self.SetLEDState(LED_WRITE_AUTOMATION, False)
		self.SetLEDState(LED_ARM, False)
		self.SetLEDState(LED_AI, False)
		self.SetLEDState(LED_LOCK, False)
		self.SetLEDState(LED_LOOP, False)
		self.SetLEDState(LED_STOP, False)
		self.SetLEDState(LED_PLAY, False)
		self.SetLEDState(LED_REC, False)

	def OnDirtyMixerTrack(self, SetTrackNum):
		if not self.ready:
			return
		
		self.dirty_mixer_tracks.add(SetTrackNum)

	def OnRefresh(self, flags: int):
		if not self.ready:
			return
		
		# Writeback dirty mixer tracks to hardware
		if bool(flags & 4) and mixer.trackNumber() in self.dirty_mixer_tracks or -1 in self.dirty_mixer_tracks:
			self.SyncHardwareFader()
		self.dirty_mixer_tracks.clear()

		# Catch up on pending HW fader syncs
		if self.pending_hw_fader_sync_sw_volts is not None:
			self.SyncHardwareFader()

		# Do LEDs
		self.SyncTransportLEDs()

	def OnMidiMsg(self, event: 'fl_classes.FlMidiMsg'):
		event.handled = True
		if not self.ready:
			return

		if event.midiId == midi.MIDI_CONTROLCHANGE:
			# Bus Choice
			if event.controlNum == CC_BUS_CHOICE:
				self.bus_choice = event.controlVal
			
			# Bus Parameter Updated
			elif event.controlNum == CC_BUS_VAL_UPDATE:
				# Fader/Mute/Solo/Arm/Jog
				if self.bus_choice == CCV_BUS_CHOICE_FADER_TOUCH_MUTE_SOLO_ARM_JOG:
					# Fader events
					if event.controlVal in (CCV_FADER_TOUCH_PRESS, CCV_FADER_TOUCH_RELEASE):
						# Multiclick logic
						if self.fader_held and self.fader_mode == FADER_MODE_FADER and event.controlVal == CCV_FADER_TOUCH_RELEASE:
							if abs(self.fader_msb - self.last_input_fader_msb) <= HW_FADER_DOUBLECLICK_MSB_LENIENCY:
								now = time.monotonic()
								if now - self.fader_multiclick_start_time <= HW_MULTICLICK_INTERVAL_SEC:
									mixer.setTrackVolume(mixer.trackNumber(), 0.8)
									self.pending_hw_fader_sync_sw_volts = 0.8
									self.last_hw_fader_sync_time_sec = 0
								else:
									self.fader_multiclick_start_time = now
							else:
								self.last_input_fader_msb = self.fader_msb
								self.SyncSoftwareFader(data_low=self.fader_lsb, data_high=self.fader_msb)

						self.fader_held = True if event.controlVal == CCV_FADER_TOUCH_PRESS else False
						self.SyncHardwareFader()

					# Mute events
					elif event.controlVal == CCV_MUTE_PRESS:
						mixer.muteTrack(mixer.trackNumber())
					# Solo events
					elif event.controlVal == CCV_SOLO_PRESS:
						mixer.soloTrack(mixer.trackNumber())
					# Arm events
					elif event.controlVal == CCV_ARM_PRESS:
						mixer.armTrack(mixer.trackNumber())

				# Pan button
				elif self.bus_choice == CCV_BUS_CHOICE_PAN:
					if event.controlVal in (CCV_PAN_PRESS, CCV_PAN_RELEASE):
						# Multiclick logic
						if self.pan_held and event.controlVal == CCV_PAN_RELEASE:
							now = time.monotonic()
							# Scale for tripleclick which can fire immediately, double click must wait for next idle
							if now - self.pan_multiclick_start_time <= HW_MULTICLICK_INTERVAL_SEC:
								self.pan_multiclick_count += 1
								self.pan_multiclick_start_time = now
								if self.pan_multiclick_count == 2:
									self.pan_multiclick_count = 0
									mixer.setTrackStereoSep(mixer.trackNumber(), 0)
							else:
								self.pan_multiclick_count = 0
								self.pan_multiclick_start_time = now
						
						self.pan_held = True if event.controlVal == CCV_PAN_PRESS else False

				# Channel Selects
				elif self.bus_choice == CCV_BUS_CHOICE_CH_SEL:
					if event.controlVal == CCV_CH_SEL_LEFT_PRESS:
						self.ch_select_left_held = True
						self.ch_select_time_pressed = time.monotonic() + HW_BUTTON_REPEAT_DELAY_SEC
					elif event.controlVal == CCV_CH_SEL_LEFT_RELEASE:
						self.ch_select_left_held = False
						self.ch_select_dir_held = None
					elif event.controlVal == CCV_CH_SEL_RIGHT_PRESS:
						self.ch_select_right_held = True
						self.ch_select_time_pressed = time.monotonic() + HW_BUTTON_REPEAT_DELAY_SEC
					elif event.controlVal == CCV_CH_SEL_RIGHT_RELEASE:
						self.ch_select_right_held = False
						self.ch_select_dir_held = None

					if (direction := int(self.ch_select_right_held) - int(self.ch_select_left_held)):
						mixer.setTrackNumber((mixer.trackNumber() + direction) % (mixer.trackCount() - 1), 0x1)

				# Play/Stop/Rec
				elif self.bus_choice == CCV_BUS_CHOICE_TRANSPORT_PLAY_STOP_REC:
					# Play events
					if event.controlVal == CCV_TRANSPORT_PLAY_PRESS:
						transport.start()
					# Stop events
					elif event.controlVal == CCV_TRANSPORT_STOP_PRESS:
						transport.stop()
					# Rec events
					elif event.controlVal == CCV_TRANSPORT_REC_PRESS:
						transport.record()

				# Loop
				elif self.bus_choice == CCV_BUS_CHOICE_TRANSPORT_LOOP:
					if event.controlVal == CCV_TRANSPORT_LOOP_PRESS:
						transport.setLoopMode()

				# AI/Lock
				elif self.bus_choice == CCV_BUS_CHOICE_AI_LOCK:
					if event.controlVal == CCV_AI_PRESS:
						self.jog2_selected = not self.jog2_selected

				# Write automation
				elif self.bus_choice == CCV_BUS_CHOICE_WRITE_AUTOMATION:
					if event.controlVal == CCV_WRITE_AUTOMATION_PRESS:
						self.TransitionFaderMode(FADER_MODE_FADER if self.fader_mode == FADER_MODE_MOD_WHEEL else FADER_MODE_MOD_WHEEL)

			# Fader moved
			elif event.controlNum in (CC_FADER_MSB, CC_FADER_LSB):
				if self.fader_mode == FADER_MODE_FADER:
					if event.controlNum == CC_FADER_MSB:
						self.fader_msb = event.controlVal
					else:
						self.fader_lsb = event.controlVal
					self.SyncSoftwareFader(data_low=self.fader_lsb, data_high=self.fader_msb)
				else:
					if event.controlNum == CC_FADER_MSB:
						event.controlNum = 1
						event.handled = False

			# Pan knob twist
			elif event.controlNum == CC_PAN_KNOB:
				if event.controlVal == CCV_PAN_CW:
					if self.pan_held:
						mixer.setTrackStereoSep(mixer.trackNumber(), utils.Limited(mixer.getTrackStereoSep(mixer.trackNumber()) + HW_PAN_STEP, -1, 1))
					else:
						mixer.setTrackPan(mixer.trackNumber(), utils.Limited(mixer.getTrackPan(mixer.trackNumber()) + HW_PAN_STEP, -1, 1))
				elif event.controlVal == CCV_PAN_CCW:
					if self.pan_held:
						mixer.setTrackStereoSep(mixer.trackNumber(), utils.Limited(mixer.getTrackStereoSep(mixer.trackNumber()) - HW_PAN_STEP, -1, 1))
					else:
						mixer.setTrackPan(mixer.trackNumber(), utils.Limited(mixer.getTrackPan(mixer.trackNumber()) - HW_PAN_STEP, -1, 1))

			# Jog wheel twist
			elif event.controlNum == CC_JOG_WHEEL:
				if event.controlVal == CCV_JOG_CW:
					if self.jog2_selected:
						ui.moveJog(1)
					else:
						ui.jog(1)
				elif event.controlVal == CCV_JOG_CCW:
					if self.jog2_selected:
						ui.moveJog(-1)
					else:
						ui.jog(-1)

		if DEBUG_MIDI_PACKETS:
			print(
				f"""OnMidiMsg fired: { 
					{
						"handled": event.handled,
						"timestamp": event.timestamp,
						"status": event.status,
						"data1": event.data1,
						"data2": event.data2,
						"port": event.port,
						"note": event.note,
						"velocity": event.velocity,
						"pressure": event.pressure,
						"progNum": event.progNum,
						"controlNum": event.controlNum,
						"controlVal": event.controlVal,
						"pitchBend": event.pitchBend,
						"sysex": event.sysex,
						"isIncrement": event.isIncrement,
						"res": event.res,
						"inEv": event.inEv,
						"outEv": event.outEv,
						"midiId": event.midiId,
						"midiChan": event.midiChan,
						"midiChanEx": event.midiChanEx,
						"pmeFlags": event.pmeFlags,
					}
				}\n"""
			)

	def OnIdle(self):
		now = time.monotonic()
		# Catch up on pending HW fader syncs
		if self.pending_hw_fader_sync_sw_volts is not None:
			self.SyncHardwareFader()

		# Repeat held CH Select buttons
		if (direction := int(self.ch_select_right_held) - int(self.ch_select_left_held)) and now - self.ch_select_time_pressed >= HW_BUTTON_REPEAT_INTERVAL_SEC:
			mixer.setTrackNumber((mixer.trackNumber() + direction) % (mixer.trackCount() - 1), 0x1)
			self.ch_select_time_pressed = now

		# Detect pan doublepress
		if not self.pan_held and self.pan_multiclick_count == 1 and (now - self.pan_multiclick_start_time) > HW_MULTICLICK_INTERVAL_SEC:
			self.pan_multiclick_count = 0
			mixer.setTrackPan(mixer.trackNumber(), 0)

		# Do LEDs
		self.SyncTransportLEDs()

		# Mark system ready after first idle interval to try and avoid noise from
		# old midi events sent before program start
		self.ready = True

	def SyncHardwareFader(self):
		if not self.fader_held and (tracknum := mixer.trackNumber()) <= 500 and self.fader_mode == FADER_MODE_FADER and device.isAssigned():
			if (now := time.monotonic()) - self.last_hw_fader_sync_time_sec >= HW_FADER_SYNC_MIN_PERIOD_SEC:
				sw_fader_volts = mixer.getTrackVolume(tracknum)
				hw_fader_volts = self.ScaleSWFaderVolts2HWFaderVolts(sw_fader_volts)
				data_high, data_low = self.FaderVoltsToMIDIBytes(hw_fader_volts)
				debugprint(f"Scaling SW fader ({sw_fader_volts}) to HW fader ({hw_fader_volts})")

				self.last_input_fader_msb = self.fader_msb = data_high
				self.fader_lsb = data_low
				device.midiOutMsg(midi.MIDI_CONTROLCHANGE, 1, CC_FADER_MSB, data_high)
				device.midiOutMsg(midi.MIDI_CONTROLCHANGE, 1, CC_FADER_LSB, data_low)
				self.last_hw_fader_sync_time_sec = now
				self.pending_hw_fader_sync_sw_volts = None
			else:
				self.pending_hw_fader_sync_sw_volts = mixer.getTrackVolume(tracknum)

	def SyncSoftwareFader(self, data_high: int, data_low: int):
		if self.fader_held and (tracknum := mixer.trackNumber()) <= 500 and self.fader_mode == FADER_MODE_FADER:
			hw_fader_volts = self.MIDIBytesToFaderVolts(data_high=data_high, data_low=data_low)
			sw_fader_volts = self.ScaleHWFaderVolts2SWFaderVolts(hw_fader_volts)
			debugprint(f"Scaling HW fader ({hw_fader_volts}) to SW fader ({sw_fader_volts})")
			mixer.setTrackVolume(tracknum, sw_fader_volts)
	
	def SyncTransportLEDs(self):
		tracknum = mixer.trackNumber()
		now = time.monotonic()
		if tracknum < 500:
			self.SetLEDState(LED_ARM, mixer.isTrackArmed(mixer.trackNumber()))
			self.SetLEDState(LED_MUTE, mixer.isTrackMuted(mixer.trackNumber()))
			# Blink SOLO if soloed
			self.SetLEDState(LED_SOLO, bool(mixer.isTrackSolo(mixer.trackNumber())) and now % 1 < 0.5)
		else:
			self.SetLEDState(LED_ARM, False)
			self.SetLEDState(LED_MUTE, False)
			self.SetLEDState(LED_SOLO, False)

		# Blink PLAY if paused
		self.SetLEDState(LED_PLAY, bool(transport.isPlaying()) or (transport.getSongPos() > 0 and now % 2 < 1))
		self.SetLEDState(LED_STOP, not bool(transport.isPlaying()))
		self.SetLEDState(LED_REC, bool(transport.isRecording()))
		self.SetLEDState(LED_LOOP, transport.getLoopMode() == 0)
		self.SetLEDState(LED_AI, self.jog2_selected)
		self.SetLEDState(LED_WRITE_AUTOMATION, self.fader_mode)

	def FaderVoltsToMIDIBytes(self, val: float):
		if val < 0 or val > 1:
			return (0x00, 0x00)
		
		level = round(16383 * val)
		data_high = (level >> 7) & 127
		data_low = level & 127

		return (data_high, data_low)
	
	def MIDIBytesToFaderVolts(self, data_high: int, data_low: int):
		if data_high < 0 or data_low < 0 or data_high > 127 or data_low > 127:
			return 0

		return (data_low + (data_high << 7)) / 16383

	def ScaleSWFaderVolts2HWFaderVolts(self, sw_volts: float):
		# FL zerodb = 0.8, HW zerodb ~ 0.745
		# HW also tops out just over 0.998
		if sw_volts <= SW_FADER_UNITY_VOLTS:
			return utils.Limited((sw_volts - SW_FADER_MIN_VOLTS) * HW_FADER_UNITY_VOLTS / (SW_FADER_UNITY_VOLTS - SW_FADER_MIN_VOLTS), 0, 1)
		else:
			return utils.Limited(HW_FADER_UNITY_VOLTS + (sw_volts - SW_FADER_UNITY_VOLTS) / (SW_FADER_MAX_VOLTS - SW_FADER_UNITY_VOLTS) * (HW_FADER_MAX_VOLTS - HW_FADER_UNITY_VOLTS), 0, 1)
		
	def ScaleHWFaderVolts2SWFaderVolts(self, hw_volts: float):
		# FL zerodb = 0.8, HW zerodb ~ 0.745
		# HW also tops out just over 0.998
		if hw_volts <= HW_FADER_UNITY_VOLTS:
			return utils.Limited((hw_volts - HW_FADER_MIN_VOLTS) * SW_FADER_UNITY_VOLTS / (HW_FADER_UNITY_VOLTS - HW_FADER_MIN_VOLTS), 0, 1)
		else:
			return utils.Limited(SW_FADER_UNITY_VOLTS + (hw_volts - HW_FADER_UNITY_VOLTS) / (HW_FADER_MAX_VOLTS - HW_FADER_UNITY_VOLTS) * (SW_FADER_MAX_VOLTS - SW_FADER_UNITY_VOLTS), 0, 1)

	def SetLEDState(self, led: tuple[int, int], state: bool):
		if device.isAssigned():
			zone, port = led
			device.midiOutMsg(0xB0, 0, 0x0C, zone)
			if state:
				device.midiOutMsg(0xB0, 0, 0x2C, (0x40 | port))
			else:
				device.midiOutMsg(0xB0, 0, 0x2C, port)

	def TransitionFaderMode(self, mode: int):
		if mode == self.fader_mode:
			return
		
		if mode == FADER_MODE_FADER:
			self.fader_mode = mode
			self.SyncHardwareFader()
		else:
			self.pending_hw_fader_sync_sw_volts = None
			self.fader_mode = mode

YamahaCC1 = TYamahaCC1()

def OnInit():
	YamahaCC1.OnInit()

def OnDeInit():
	YamahaCC1.OnDeInit()

def OnDirtyMixerTrack(SetTrackNum):
	YamahaCC1.OnDirtyMixerTrack(SetTrackNum)

def OnRefresh(Flags):
	YamahaCC1.OnRefresh(Flags)

def OnMidiMsg(event):
	YamahaCC1.OnMidiMsg(event)

def OnDoFullRefresh():
	YamahaCC1.OnRefresh(0xFFFF)

def OnIdle():
	YamahaCC1.OnIdle()
