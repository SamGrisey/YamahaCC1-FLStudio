# YamahaCC1-FLStudio
Yamaha CC1 implementation for FL Studio

## Installation
1. Make sure you've installed the Elgato StreamDeck software as well as the CC1 software provided by Yamaha (Read your [manual](https://manual.yamaha.com/audio/streaming_gaming/cc1/sp/en/)).
2. Install [Stream Deck Midi plugin](https://marketplace.elgato.com/product/midi-b068a591-1a69-48fe-9206-b2d24762228b). It appears as ~$17 USD on the search results page but upon clicking into it, the button changed to "add to StreamDeck" and I wasn't charged. If you wish, you may skip steps 2, 2a, 3, 5, 6, and 8b to forego the streamdeck functionality and this prerequisite, but you did just spent >$400 on hardware so....
	* a. Follow [this guide](https://trevligaspel.se/streamdeck/midi/index.php/miscellaneous/virtual-midi-ports) to set up loopMidi. We only need the virtual device named _StreamDeck2Daw_, not _Daw2StreamDeck_ as FL has problems treating different logical device names as the same physical device on each program relaunch.
3. Copy the folder `CC1StreamDeckAssets` to your documents.
4. Copy the CONTENTS of the folder `FL Studio Driver` to  `Documents\Image-Line\Data\FL Studio\Settings\Hardware`.
5. Double click `FL Studio.streamDeckProfile` to import the profile into the Elgato StreamDeck software. Ensure the device the profile is using is set to `CC1`.
6. For good measure, restart StreamDeck and Yamaha Control Center just to make sure all assets are rescanned.
7. In the Yamaha Control Center software, make sure you're on the `Stream Deck Link` profile within the `Pro Tools` folder.
8. In FL Studio, navigate to `OPTIONS --> MIDI settings`. 
	* a. Under `Input`, enable `CC Virtual MIDI Driver Port 1`, set the channel to 60, and set the controller type to `Yamaha CC1`. Under `Output`, select `CC Virtual MIDI Driver Port 1`, set the channel to 60, and DISABLE `Send Master Sync`. 
	* b. Under `Input`, enable `StreamDeck2Daw`, set the channel to 61, and set the controller type to `Yamaha CC1 Keypad`. Under `Output`, select `StreamDeck2Daw`, set the channel to 61, and DISABLE `Send Master Sync`.
## Configuration
##### SW_FADER_MIN_VOLTS/SW_FADER_MAX_VOLTS/SW_FADER_UNITY_VOLTS
* Voltage values from FL Studio which represent -inf, Unity, and Maximum gain on a mixer track fader. Should be left unchanged.
##### HW_FADER_MIN_VOLTS/HW_FADER_MAX_VOLTS/HW_FADER_UNITY_VOLTS
* FL Studio mixer track fader voltage values which when translated through ScaleSWFaderVolts2HWFaderVolts() correspond to -inf, Unity, and Maximum gain on the hardware fader. May need to be tweaked slightly if you observe a mismatch between software fader position and hardware fader position when moving the SOFTWARE fader.
##### HW_FADER_SYNC_MIN_PERIOD_SEC
* The minimum duration of time in seconds between each position command sent to the hardware fader. Used to avoid thrashing the motor with lots of tiny position update commands.
##### HW_MULTICLICK_INTERVAL_SEC
* The duration of time in seconds a user has to input another button press to keep a multiclick count going.
##### HW_FADER_DOUBLECLICK_MSB_LENIENCY
* How sensitive the fader is to movement before it ignores a doubleclick input. Larger values permit more fader movement before ignoring the doubleclick. If you do not want the fader doubleclick functionality at all, set this to -1.
##### HW_BUTTON_REPEAT_INTERVAL_SEC
* The duration of time in seconds between repeat button inputs while a supported physical button is held.
##### HW_BUTTON_REPEAT_DELAY_SEC
* The duration of time in seconds between a supported physical button being held and when repeat button inputs begin.
##### HW_PAN_STEP
* Step size of the pan knob in pct/100. Ex: 0.02 = 2% change per twist event.
## Known Issues
#### Some of my mixer tracks are really laggy and unresponsive to processing controller input
* This issue stems from track plugin delay compensation (the little orange clock button underneath the track effect master toggle). When this value gets large, the track becomes nigh unresponsive to controller input. For reference, my master channel typically sits at ~650ms of plugin latency and is absolutely unusable with the CC1 until I disable effects. The root cause for why inputs seem to be altogether dropped with increasing track plugin delay is not known.
#### Sometimes pressing a StreamDeck button to switch the active window doesn't work
* I believe this issue stems from having the window in question in "detached" mode and placed on another monitor. Happens all the time to my Playlist window. The root cause is unknown since the api calls are being made correctly; spam some of the other window buttons and then try your desired window button again. That usually works for some reason.
#### Pressing the `R` key toggles the light on the `W` key
* This is a bug in Yamaha's Mackie HUI implementation, the `W` and `R` keys broadcast the same series of MIDI events and are indistinguishable from each other despite calling different actions in the HUI driver.
* Fun fact: While the LED for the `W` key is properly addressable, the LED for the `R` is is only addressable by writing byte values which are out-of-bounds of the HUI spec. Attempting to "cheat" in this way to gain control over the `R` LED leads to undefined side effects with the `W` LED as well.