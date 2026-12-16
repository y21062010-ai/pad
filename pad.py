import subprocess
import threading
import time
import webbrowser
import zlib
import tkinter as tk
from tkinter import messagebox
import pygame
import hid
import vgamepad as vg

# change this color: red, green, blue from 0 to 255
LIGHT = (0, 80, 255)
ACCENT = '#%02x%02x%02x' % LIGHT
BG = '#14161f'
VIGEM_PAGE = 'https://github.com/nefarius/ViGEmBus/releases'

state = {'status': 'Waiting for controller...', 'stop': False, 'real': None}


def vigem_installed():
    try:
        out = subprocess.run(['sc', 'query', 'ViGEmBus'], capture_output=True,
                             text=True, creationflags=0x08000000)
        return 'RUNNING' in out.stdout or 'STOPPED' in out.stdout
    except Exception:
        return False


def set_lightbar(r, g, b):
    for d in hid.enumerate(0x054C, 0x09CC):
        try:
            h = hid.device()
            h.open_path(d['path'])
            buf = bytearray(78)
            buf[0:11] = [0x11, 0xC0, 0xA0, 0xF7, 0x04, 0, 0, 0, r, g, b]
            crc = zlib.crc32(bytes([0xA2]) + bytes(buf[:74])) & 0xFFFFFFFF
            buf[74:78] = crc.to_bytes(4, 'little')
            h.write(bytes(buf))
            h.close()
            return True
        except Exception:
            pass
    return False


def stick(v):
    return int(max(-1, min(1, v)) * 32767)


def trig(v):
    return int((max(-1, min(1, v)) + 1) / 2 * 255)


def bridge():
    pygame.init()
    pygame.joystick.init()
    while not state['stop']:
        pygame.joystick.quit()
        pygame.joystick.init()
        if pygame.joystick.get_count() > 0:
            break
        time.sleep(1)
    real = pygame.joystick.Joystick(0)
    state['real'] = real
    state['status'] = 'Connected: ' + real.get_name()
    set_lightbar(*LIGHT)
    fake = vg.VX360Gamepad()
    B = vg.XUSB_BUTTON
    btn = {
        0: B.XUSB_GAMEPAD_A, 1: B.XUSB_GAMEPAD_B,
        2: B.XUSB_GAMEPAD_X, 3: B.XUSB_GAMEPAD_Y,
        4: B.XUSB_GAMEPAD_BACK, 6: B.XUSB_GAMEPAD_START,
        7: B.XUSB_GAMEPAD_LEFT_THUMB, 8: B.XUSB_GAMEPAD_RIGHT_THUMB,
        9: B.XUSB_GAMEPAD_LEFT_SHOULDER, 10: B.XUSB_GAMEPAD_RIGHT_SHOULDER,
        11: B.XUSB_GAMEPAD_DPAD_UP, 12: B.XUSB_GAMEPAD_DPAD_DOWN,
        13: B.XUSB_GAMEPAD_DPAD_LEFT, 14: B.XUSB_GAMEPAD_DPAD_RIGHT,
    }

    def on_rumble(client, target, large, small, led, user_data):
        real.rumble(small / 255, large / 255, 200)

    fake.register_notification(callback_function=on_rumble)
    while not state['stop']:
        pygame.event.pump()
        for i, b in btn.items():
            if i < real.get_numbuttons() and real.get_button(i):
                fake.press_button(button=b)
            else:
                fake.release_button(button=b)
        fake.left_joystick(stick(real.get_axis(0)), stick(-real.get_axis(1)))
        fake.right_joystick(stick(real.get_axis(2)), stick(-real.get_axis(3)))
        fake.left_trigger(trig(real.get_axis(4)))
        fake.right_trigger(trig(real.get_axis(5)))
        fake.update()
        time.sleep(0.008)


def test_rumble():
    if state['real']:
        state['real'].rumble(1.0, 1.0, 500)


def main():
    root = tk.Tk()
    root.title('Pad Bridge')
    root.geometry('360x320')
    root.configure(bg=BG)
    if not vigem_installed():
        if messagebox.askyesno('Driver missing',
                               'The ViGEmBus driver is not installed.\n'
                               'Open the download page now?\n\n'
                               'Download the latest ViGEmBus setup (x64), '
                               'install it, then run this app again.'):
            webbrowser.open(VIGEM_PAGE)
        root.destroy()
        return
    tk.Label(root, text='PAD BRIDGE', fg=ACCENT, bg=BG,
             font=('Segoe UI', 20, 'bold')).pack(pady=(24, 4))
    tk.Label(root, text='PS4 controller to Xbox 360', fg='#9aa0b4', bg=BG,
             font=('Segoe UI', 10)).pack()
    canvas = tk.Canvas(root, width=120, height=120, bg=BG, highlightthickness=0)
    canvas.pack(pady=16)
    canvas.create_oval(10, 10, 110, 110, fill=ACCENT, outline='')
    status = tk.Label(root, text=state['status'], fg='white', bg=BG,
                      font=('Segoe UI', 11))
    status.pack()
    tk.Button(root, text='Test rumble', command=test_rumble, bg=ACCENT,
              fg='white', relief='flat', font=('Segoe UI', 11, 'bold'),
              padx=20, pady=6).pack(pady=16)

    def refresh():
        status.config(text=state['status'])
        root.after(500, refresh)

    refresh()
    threading.Thread(target=bridge, daemon=True).start()
    root.mainloop()
    state['stop'] = True


main()
