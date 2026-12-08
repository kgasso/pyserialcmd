#!/usr/bin/env python3
# -*- coding: utf-8 -*-
""" Sends the commands in a file to a serial device.

The command file is plain text. Each line is either a command, written as hex
bytes (for example "A0 01 01 A2"), or "sleep <seconds>" to pause before the
next line. Anything after a "#" is a comment. The whole file is checked before
the serial port is opened. Replies from the device are not read.

Serial port settings can be changed with command line switches. Use the --help
switch to see a full list of parameters, or --list-ports to see the serial ports
on this computer.

This program is free software: you can redistribute it and/or modify it under
the terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later
version.

This program is distributed in the hope that it will be useful, but WITHOUT
ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
You should have received a copy of the GNU General Public License along with
this program. If not, see <http://www.gnu.org/licenses/>.
"""

__author__ = "Kameron Gasso"
__copyright__ = "Copyright 2026, Kameron Gasso"
__license__ = "GPLv3"
__version__ = "1.0.1"
__date__ = "2026/12/07"
__maintainer__ = "Kameron Gasso"
__email__ = "kameron@gasso.org"
__status__ = "Production"

import sys
import time
import argparse

import serial
from serial.tools import list_ports

# Longest time, in seconds, to wait for the port to take or transmit a command.
WRITE_TIMEOUT = 5

# Longest pause, in seconds, that a single "sleep" line may ask for (one day).
MAX_SLEEP = 86400


def baud_rate(value):
    """ argparse type for the baud rate: a whole number greater than zero. """
    try:
        rate = int(value)
    except ValueError:
        rate = 0
    if rate <= 0:
        raise argparse.ArgumentTypeError(
            'invalid baud rate {!r}, expected a positive whole number'.format(value))
    return rate


def fail(message):
    """ Print an error message and exit with a failure status. """
    sys.stderr.write(message + '\n')
    sys.exit(1)


class ListPorts(argparse.Action):
    """ argparse action for --list-ports: print the serial ports and exit. """

    def __init__(self, option_strings, dest, **kwargs):
        super().__init__(option_strings, dest, nargs=0, **kwargs)

    def __call__(self, parser, namespace, values, option_string=None):
        ports = sorted(list_ports.comports())
        for port in ports:
            print('{}  {}'.format(port.device, port.description))
        if not ports:
            print('No serial ports found.')
        parser.exit()


def parse_args():
    """ Read the command line. """
    parser = argparse.ArgumentParser(
        description='Send the commands in a file to a serial device.')

    parser.add_argument(
        'SERIALPORT',
        help="serial port name")

    parser.add_argument(
        'FILENAME',
        help="filename holding commands to send via serial")

    parser.add_argument(
        'BAUDRATE',
        type=baud_rate,
        nargs='?',
        help='set baud rate, default: %(default)s',
        default=9600)

    parser.add_argument(
        '--list-ports',
        action=ListPorts,
        help='list the serial ports on this computer and exit')

    group = parser.add_argument_group('serial port')

    group.add_argument(
        "--bytesize",
        choices=[5, 6, 7, 8],
        type=int,
        help="set bytesize, one of {5 6 7 8}, default: 8",
        default=8)

    group.add_argument(
        "--parity",
        choices=['N', 'E', 'O', 'S', 'M'],
        type=lambda c: c.upper(),
        help="set parity, one of {N E O S M}, default: N",
        default='N')

    group.add_argument(
        "--stopbits",
        choices=[1, 1.5, 2],
        type=float,
        help="set stopbits, one of {1 1.5 2}, default: 1",
        default=1)

    group.add_argument(
        '--rtscts',
        action='store_true',
        help='enable RTS/CTS flow control (default off)',
        default=False)

    group.add_argument(
        '--xonxoff',
        action='store_true',
        help='enable software flow control (default off)',
        default=False)

    group.add_argument(
        '--rts',
        type=int,
        choices=[0, 1],
        help='set initial RTS line state (possible values: 0, 1)',
        default=None)

    group.add_argument(
        '--dtr',
        type=int,
        choices=[0, 1],
        help='set initial DTR line state (possible values: 0, 1)',
        default=None)

    return parser.parse_args()


def load_commands(filename):
    """ Read a command file into a list of steps.

    Each step is either bytes to send or a number of seconds to sleep.
    Raises ValueError if a line is not understood or there is nothing to send.
    """
    steps = []

    # "utf-8-sig" also accepts files saved with a byte order mark.
    with open(filename, encoding='utf-8-sig') as command_file:
        for number, line in enumerate(command_file, start=1):
            text = line.split('#', 1)[0].strip()
            if not text:
                continue

            words = text.split()
            try:
                if words[0].lower() == 'sleep':
                    if len(words) != 2:
                        raise ValueError
                    seconds = float(words[1])
                    if not 0 <= seconds <= MAX_SLEEP:
                        raise ValueError
                    steps.append(seconds)
                else:
                    steps.append(bytes.fromhex(text))
            except ValueError:
                raise ValueError(
                    'line {}: expected hex bytes or "sleep <seconds>", got "{}"'.format(number, text))

    if not any(isinstance(step, bytes) for step in steps):
        raise ValueError('no commands to send')

    return steps


def open_port(args):
    """ Open the serial port with the settings from the command line. """
    try:
        ser = serial.serial_for_url(args.SERIALPORT, do_not_open=True)
    except (serial.SerialException, ValueError) as e:
        fail('Invalid serial port {}: {}'.format(args.SERIALPORT, e))

    ser.baudrate = args.BAUDRATE
    ser.bytesize = args.bytesize
    ser.parity = args.parity
    ser.stopbits = args.stopbits
    ser.rtscts = args.rtscts
    ser.xonxoff = args.xonxoff
    ser.write_timeout = WRITE_TIMEOUT

    if args.rts is not None:
        ser.rts = args.rts

    if args.dtr is not None:
        ser.dtr = args.dtr

    try:
        ser.open()
    except (serial.SerialException, OSError, ValueError) as e:
        fail('Could not open serial port {}: {}'.format(ser.name, e))

    return ser


def wait_until_sent(ser):
    """ Wait for the output buffer to empty, giving up after WRITE_TIMEOUT.

    ser.flush() has no timeout of its own, so a stalled device could hang it.
    """
    # Only real serial ports report what is still waiting to be transmitted.
    # (loop:// counts unread bytes instead, and network ports have no count.)
    if isinstance(ser, serial.Serial):
        deadline = time.monotonic() + WRITE_TIMEOUT
        while ser.out_waiting:
            if time.monotonic() > deadline:
                raise serial.SerialTimeoutException('Write timeout')
            time.sleep(0.01)
    ser.flush()


def main():
    args = parse_args()

    # Load the command file first, so a bad path or typo never touches the port.
    try:
        steps = load_commands(args.FILENAME)
    except (OSError, ValueError) as e:
        fail('Could not load command file {}: {}'.format(args.FILENAME, e))

    ser = open_port(args)
    try:
        for step in steps:
            if isinstance(step, bytes):
                ser.write(step)
                wait_until_sent(ser)
            else:
                time.sleep(step)
    except serial.SerialTimeoutException:
        # Drop the unsent bytes, otherwise closing the port can stall too.
        ser.reset_output_buffer()
        fail('Timed out sending to {}, check the device and flow control settings'.format(ser.name))
    except (serial.SerialException, OSError) as e:
        fail('Could not send command to {}: {}'.format(ser.name, e))
    except KeyboardInterrupt:
        fail('Interrupted, the remaining commands were not sent')
    finally:
        ser.close()


if __name__ == '__main__':
    main()
