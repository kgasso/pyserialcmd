# pyserialcmd
Small python script to send a command file to a serial device. I originally wrote this to send scripted commands to a serial-controlled tower light (in my case an ANDONT Stack LED USB Tower Light).

**STEP 1:** Install required modules (pyserial)

```
pip install -r requirements.txt
```

On Linux, see [Linux setup](#linux-setup) if this fails.

**STEP 2:** Populate your commands file. This is a plain text file, such as:

```
# red alert
A0 01 01 A2   # red on solid
A0 04 01 A5   # beep on
sleep 5
A0 04 00 A4   # beep off
A0 01 00 A1   # red off
```

- Each command is one line of hex bytes. Commands are sent in order.
- `sleep 5` pauses for 5 seconds. Decimals such as `sleep 0.5` also work.
- Anything after a `#` is a comment. Blank lines are ignored.

The whole file is checked before anything is sent. Ready-made examples are in the `cmds` folder, including `traffic-light.txt`, which cycles through green, yellow and red.

**Upgrading?** Older command files written as Python (`cmd = [...]`) no longer work. Rewrite each one as a line of hex bytes.

**STEP 3:** Execute the command, passing in the serial port and path to the commands file.

On Windows:

```powershell
python pyserialcmd.py COM4 cmds\traffic-light.txt
```

On Linux:

```bash
./pyserialcmd.py /dev/ttyUSB0 cmds/traffic-light.txt
```

If you don't know the name of your serial port, list the ports on your computer:

```
python pyserialcmd.py --list-ports
```

On Linux, use `./pyserialcmd.py --list-ports`.

You can also pass in other parameters for specific serial port settings. Run the script with `--help` for a full list.

This isn't an overly complicated script, but it fit my needs for controlling a tower light. Hopefully this will help someone out with getting their own little project off the ground!

## Linux setup

Recent versions of Debian and Ubuntu block `pip install` outside a virtual environment. Either install pyserial from the system packages:

```bash
sudo apt install python3-serial
```

or use a virtual environment (you may need `sudo apt install python3-venv` first):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

If opening the port fails with "Permission denied", add your user to the `dialout` group, then log out and back in:

```bash
sudo usermod -aG dialout $USER
```
