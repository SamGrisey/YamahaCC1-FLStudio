# name=Yamaha CC1 Keypad
# url=
# supportedDevices=CC1
# version 2026.3.1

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
DEBUG_PRINTING = True

# Writable Controller addresses
CC_SELECTED_CH_VU_OUT_L = 23
CC_SELECTED_CH_VU_OUT_R = 24
CC_SELECTED_WINDOW_OUT = 25
CC_BOOL_FLAGS_OUT_0 = 30
CC_BOOL_FLAGS_OUT_1 = 31
CC_BOOL_FLAGS_OUT_2 = 32

# Readable Controller addresses
CC_PLAYLIST_TOOL_IN = 20
CC_SELECT_WINDOW_IN = 26
CC_HIDE_WINDOW_IN = 27
CC_REQUEST_REFRESH_IN = 28
CC_HOTKEY_IN = 29

# Outbound boolean flags
MIXER_WINDOW_FOCUSED = 1
CHANNEL_RACK_WINDOW_FOCUSED = 2
PLAYLIST_WINDOW_FOCUSED = 4
PIANO_ROLL_WINDOW_FOCUSED = 8
B_MIXER_TRACK_EFFECTS_ENABLED = 16
B_MIXER_REVERSE_POLARITY_ENABLED = 32
B_MIXER_SWAP_LR_ENABLED = 64

# Hotkey CC values
CCV_HK_JUMP_TO_FIRST_NEXT_EMPTY = 1
CCV_HK_LINK_TRACK_TO_CHANNEL = 2
CCV_HK_TOGGLE_MIXER_TRACK_EFFECTS = 3
CCV_HK_TOGGLE_MIXER_REVERSE_POLARITY = 4
CCV_HK_TOGGLE_MIXER_SWAP_LR = 5

# FL to Cubase VU Scale Approximation
PLUS_10_FL_VOLTS = 1.3031
PLUS_5_FL_VOLTS = 1.1507
UNITY_FL_VOLTS = 1.0
MINUS_5_FL_VOLTS = 0.8503
MINUS_10_FL_VOLTS = 0.7050
MINUS_20_FL_VOLTS = 0.4362
MINUS_30_FL_VOLTS = 0.2220
MINUS_40_FL_VOLTS = 0.0916
MINUS_50_FL_VOLTS = 0.0327
PLUS_10_CUBASE_MIDI = 122
PLUS_5_CUBASE_MIDI = 113
UNITY_CUBASE_MIDI = 98
MINUS_5_CUBASE_MIDI = 83
MINUS_10_CUBASE_MIDI = 70
MINUS_20_CUBASE_MIDI = 53
MINUS_30_CUBASE_MIDI = 41
MINUS_40_CUBASE_MIDI = 27
MINUS_50_CUBASE_MIDI = 18

def debugprint(d):
	if DEBUG_PRINTING:
		print(d)

class TYamahaCC1KP():
	def __init__(self):
		self.selected_window = None
		self.dirty_mixer_tracks = set()

		self.last_bool_byte = None

		self.WriteSelectedChannelVU()
		self.SendBoolFlags()

	def OnInit(self):
		self.__init__()

	def OnDeInit(self):
		pass

	def OnDirtyMixerTrack(self, SetTrackNum):
		self.dirty_mixer_tracks.add(SetTrackNum)

	def OnRefresh(self, flags: int):
		if bool(flags & 4) and mixer.trackNumber() in self.dirty_mixer_tracks or -1 in self.dirty_mixer_tracks:
			pass
		self.dirty_mixer_tracks.clear()

		self.SendBoolFlags()
		self.WriteSelectedChannelVU()

	def OnMidiMsg(self, event: 'fl_classes.FlMidiMsg'):
		if event.midiId == midi.MIDI_CONTROLCHANGE:
			# Change selected window
			if event.controlNum == CC_SELECT_WINDOW_IN:
				ui.showWindow(event.controlVal)
				ui.setFocused(event.controlVal)
			
			elif event.controlNum == CC_PLAYLIST_TOOL_IN:
				playlist.selectTool(event.controlVal)

			# Hide Window
			elif event.controlNum == CC_HIDE_WINDOW_IN:
				ui.hideWindow(event.controlVal)
			
			# Request to send full state to StreamDeck
			elif event.controlNum == CC_REQUEST_REFRESH_IN:
				self.WriteSelectedChannelVU()
				self.SendBoolFlags(True)

			# Generic hotkey request
			elif event.controlNum == CC_HOTKEY_IN:
				if event.controlVal == CCV_HK_JUMP_TO_FIRST_NEXT_EMPTY:
					patterns.findFirstNextEmptyPat(flags=0)
				elif event.controlVal == CCV_HK_LINK_TRACK_TO_CHANNEL:
					mixer.linkTrackToChannel(0)
				elif event.controlVal == CCV_HK_TOGGLE_MIXER_TRACK_EFFECTS:
					tracknum = mixer.trackNumber()
					if tracknum <= 500:
						mixer.enableTrackSlots(tracknum, -1)
						self.SendBoolFlags()
				elif event.controlVal == CCV_HK_TOGGLE_MIXER_REVERSE_POLARITY:
					tracknum = mixer.trackNumber()
					if tracknum <= 500:
						mixer.revTrackPolarity(tracknum, -1)
						self.SendBoolFlags()
				elif event.controlVal == CCV_HK_TOGGLE_MIXER_SWAP_LR:
					tracknum = mixer.trackNumber()
					if tracknum <= 500:
						mixer.swapTrackChannels(tracknum, -1)
						self.SendBoolFlags()
		
		event.handled = True
			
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

		self.SendBoolFlags()
		self.WriteSelectedChannelVU()
		# print('OnIdle fired')

	def SendBoolFlags(self, force_update: bool = False):
		if device.isAssigned():
			byte = 0x00

			tracknum = mixer.trackNumber()
			if tracknum <= 500:
				byte |= (B_MIXER_TRACK_EFFECTS_ENABLED if mixer.isTrackSlotsEnabled(tracknum) else 0)
				byte |= (B_MIXER_REVERSE_POLARITY_ENABLED if mixer.isTrackRevPolarity(tracknum) else 0)
				byte |= (B_MIXER_SWAP_LR_ENABLED if mixer.isTrackSwapChannels(tracknum) else 0)

			x = ui.getFocusedFormID()
			x = x if x >= 0 and x < 4 else 127
			byte |= (MIXER_WINDOW_FOCUSED if x == 0 else 0)
			byte |= (CHANNEL_RACK_WINDOW_FOCUSED if x == 1 else 0)
			byte |= (PLAYLIST_WINDOW_FOCUSED if x == 2 else 0)
			byte |= (PIANO_ROLL_WINDOW_FOCUSED if x == 3 else 0)

			if force_update or self.last_bool_byte is None or self.last_bool_byte != byte:
				self.last_bool_byte = byte
				device.midiOutMsg(midi.MIDI_CONTROLCHANGE, 0, CC_BOOL_FLAGS_OUT_0, byte)

	def WriteSelectedChannelVU(self):
		if device.isAssigned():
			track = mixer.trackNumber()
			if track <= 500:
				val_r = self.FLVUVolts2CubaseMidi(mixer.getTrackPeaks(track, 1))
				val_l = self.FLVUVolts2CubaseMidi(mixer.getTrackPeaks(track, 0))
				device.midiOutMsg(midi.MIDI_CONTROLCHANGE, 0, CC_SELECTED_CH_VU_OUT_R, val_r)
				device.midiOutMsg(midi.MIDI_CONTROLCHANGE, 0, CC_SELECTED_CH_VU_OUT_L, val_l)

	def FLVUVolts2CubaseMidi(self, fl_volts: int):
		if fl_volts <= MINUS_50_FL_VOLTS:  # Below -50db
			x = (fl_volts / MINUS_50_FL_VOLTS) * MINUS_50_CUBASE_MIDI
		elif fl_volts <= MINUS_40_FL_VOLTS:  # Between -50db & -40db
			x = MINUS_50_CUBASE_MIDI + ( ((fl_volts - MINUS_50_FL_VOLTS) / (MINUS_40_FL_VOLTS - MINUS_50_FL_VOLTS)) * (MINUS_40_CUBASE_MIDI - MINUS_50_CUBASE_MIDI) )
		elif fl_volts <= MINUS_30_FL_VOLTS:  # Between -40db & -30db
			x = MINUS_40_CUBASE_MIDI + ( ((fl_volts - MINUS_40_FL_VOLTS) / (MINUS_30_FL_VOLTS - MINUS_40_FL_VOLTS)) * (MINUS_30_CUBASE_MIDI - MINUS_40_CUBASE_MIDI) )
		elif fl_volts <= MINUS_20_FL_VOLTS:  # Between -30db & -20db
			x = MINUS_30_CUBASE_MIDI + ( ((fl_volts - MINUS_30_FL_VOLTS) / (MINUS_20_FL_VOLTS - MINUS_30_FL_VOLTS)) * (MINUS_20_CUBASE_MIDI - MINUS_30_CUBASE_MIDI) )
		elif fl_volts <= MINUS_10_FL_VOLTS:  # Between -20db & -10db
			x = MINUS_20_CUBASE_MIDI + ( ((fl_volts - MINUS_20_FL_VOLTS) / (MINUS_10_FL_VOLTS - MINUS_20_FL_VOLTS)) * (MINUS_10_CUBASE_MIDI - MINUS_20_CUBASE_MIDI) )
		elif fl_volts <= MINUS_5_FL_VOLTS:  # Between -10db & -5db
			x = MINUS_10_CUBASE_MIDI + ( ((fl_volts - MINUS_10_FL_VOLTS) / (MINUS_5_FL_VOLTS - MINUS_10_FL_VOLTS)) * (MINUS_5_CUBASE_MIDI - MINUS_10_CUBASE_MIDI) )
		elif fl_volts <= UNITY_FL_VOLTS:  # Between -5db & U
			x = MINUS_5_CUBASE_MIDI + ( ((fl_volts - MINUS_5_FL_VOLTS) / (UNITY_FL_VOLTS - MINUS_5_FL_VOLTS)) * (UNITY_CUBASE_MIDI - MINUS_5_CUBASE_MIDI) )
		elif fl_volts <= PLUS_5_FL_VOLTS:  # Between U & +5db
			x = UNITY_CUBASE_MIDI + ( ((fl_volts - UNITY_FL_VOLTS) / (PLUS_5_FL_VOLTS - UNITY_FL_VOLTS)) * (PLUS_5_CUBASE_MIDI - UNITY_CUBASE_MIDI) )
		else:  # Above +5db
			x = PLUS_5_CUBASE_MIDI + ( ((fl_volts - PLUS_5_FL_VOLTS) / (PLUS_10_FL_VOLTS - PLUS_5_FL_VOLTS)) * (PLUS_10_CUBASE_MIDI - PLUS_5_CUBASE_MIDI) )

		return utils.Limited(round(x), 0, 127)

YamahaCC1KP = TYamahaCC1KP()

def OnInit():
	YamahaCC1KP.OnInit()

def OnDeInit():
	YamahaCC1KP.OnDeInit()

def OnRefresh(Flags):
	YamahaCC1KP.OnRefresh(Flags)

def OnMidiMsg(event):
	YamahaCC1KP.OnMidiMsg(event)

def OnDoFullRefresh():
	YamahaCC1KP.OnRefresh(0xFFFF)

def OnIdle():
	YamahaCC1KP.OnIdle()

def OnDirtyMixerTrack(SetTrackNum):
	YamahaCC1KP.OnDirtyMixerTrack(SetTrackNum)
