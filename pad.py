import os; os.environ['SDL_JOYSTICK_HIDAPI'] = '0'; os.environ['SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS'] = '1'
import subprocess
import threading
import time
import webbrowser
import zlib
from tkinter import messagebox
import customtkinter as ctk
import pygame
import hid
import vgamepad as vg

# change this color: red, green, blue from 0 to 255
LIGHT = (0, 80, 255)
ACCENT = '#%02x%02x%02x' % LIGHT
BG = '#0f111a'
CARD = '#1a1d2b'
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
    ctk.set_appearance_mode('dark')
    root = ctk.CTk()
    root.title('Pad Bridge')
    root.geometry('380x470')
    root.resizable(False, False)
    root.configure(fg_color=BG)
    if not vigem_installed():
        if messagebox.askyesno('Driver missing',
                               'The ViGEmBus driver is not installed.\n'
                               'Open the download page now?\n\n'
                               'Download the latest ViGEmBus setup (x64), '
                               'install it, then run this app again.'):
            webbrowser.open(VIGEM_PAGE)
        root.destroy()
        return

    ctk.CTkLabel(root, text='Pad Bridge', text_color=ACCENT,
                 font=ctk.CTkFont(family='Segoe UI', size=30, weight='bold')
                 ).pack(pady=(32, 0))
    ctk.CTkLabel(root, text='PS4 controller to Xbox 360', text_color='#8b91a8',
                 font=ctk.CTkFont(family='Segoe UI', size=14)).pack(pady=(2, 18))

    card = ctk.CTkFrame(root, corner_radius=24, fg_color=CARD, width=320, height=190)
    card.pack(padx=30)
    card.pack_propagate(False)
    ctk.CTkFrame(card, width=84, height=84, corner_radius=42,
                 fg_color=ACCENT).pack(pady=(26, 14))
    row = ctk.CTkFrame(card, fg_color='transparent')
    row.pack()
    dot = ctk.CTkLabel(row, text='\u25cf', text_color='#f5a623',
                       font=ctk.CTkFont(size=16))
    dot.pack(side='left', padx=(0, 6))
    status = ctk.CTkLabel(row, text=state['status'], text_color='white',
                          font=ctk.CTkFont(family='Segoe UI', size=14))
    status.pack(side='left')

    ctk.CTkButton(root, text='Test rumble', command=test_rumble, height=46,
                  width=320, corner_radius=14, fg_color=ACCENT,
                  hover_color='#1d4ed8',
                  font=ctk.CTkFont(family='Segoe UI', size=16, weight='bold')
                  ).pack(pady=24)

    def refresh():
        status.configure(text=state['status'])
        dot.configure(text_color='#34d399' if state['real'] else '#f5a623')
        root.after(500, refresh)

    refresh()
    threading.Thread(target=bridge, daemon=True).start()
    root.mainloop()
    state['stop'] = True


main()
