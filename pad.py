import os
os.environ['SDL_JOYSTICK_HIDAPI'] = '0'
os.environ['SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS'] = '1'
import subprocess, threading, time, webbrowser, zlib
from tkinter import messagebox
import customtkinter as ctk
import pygame
import hid
import vgamepad as vg

BG = '#0f111a'
CARD = '#1a1d2b'
VIGEM_PAGE = 'https://github.com/nefarius/ViGEmBus/releases'

state = {'status': 'Stopped', 'stop': threading.Event(), 'running': False,
         'real': None, 'color': [0, 80, 255]}


def hexcolor(c):
    return '#%02x%02x%02x' % tuple(c)


def vigem_installed():
    try:
        out = subprocess.run(['sc', 'query', 'ViGEmBus'], capture_output=True,
                             text=True, creationflags=0x08000000)
        return 'RUNNING' in out.stdout or 'STOPPED' in out.stdout
    except Exception:
        return False


def send_report(color, small=0, large=0):
    for pid in (0x09CC, 0x05C4):
        for d in hid.enumerate(0x054C, pid):
            try:
                h = hid.device()
                h.open_path(d['path'])
                buf = bytearray(78)
                buf[0:11] = [0x11, 0xC0, 0xA0, 0xF7, 0x04, 0,
                             small, large, color[0], color[1], color[2]]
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
    state['running'] = True
    fake = None
    try:
        pygame.init()
        pygame.joystick.init()
        state['status'] = 'Searching for controller...'
        while not state['stop'].is_set():
            pygame.joystick.quit()
            pygame.joystick.init()
            if pygame.joystick.get_count() > 0:
                break
            time.sleep(1)
        if state['stop'].is_set():
            return
        real = pygame.joystick.Joystick(0)
        state['real'] = real
        send_report(state['color'])
        fake = vg.VX360Gamepad()
        fake.update()
        state['status'] = 'Bridging: ' + real.get_name()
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
            send_report(state['color'], small, large)

        fake.register_notification(callback_function=on_rumble)
        while not state['stop'].is_set():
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
        state['status'] = 'Stopped'
    except Exception as e:
        state['status'] = 'Error: ' + repr(e)
    finally:
        state['real'] = None
        state['running'] = False
        if fake is not None:
            try:
                fake.reset()
                fake.update()
            except Exception:
                pass
            del fake


def start():
    if state['running']:
        return
    state['stop'].clear()
    threading.Thread(target=bridge, daemon=True).start()


def stop():
    state['stop'].set()


def main():
    ctk.set_appearance_mode('dark')
    root = ctk.CTk()
    root.title('Pad Bridge')
    root.geometry('380x720')
    root.resizable(False, False)
    root.configure(fg_color=BG)
    if not vigem_installed():
        if messagebox.askyesno('Driver missing',
                               'The ViGEmBus driver is not installed.\n'
                               'Open the download page now?'):
            webbrowser.open(VIGEM_PAGE)
        root.destroy()
        return

    title = ctk.CTkLabel(root, text='Pad Bridge', text_color=hexcolor(state['color']),
                         font=ctk.CTkFont(family='Segoe UI', size=30, weight='bold'))
    title.pack(pady=(24, 0))
    ctk.CTkLabel(root, text='PS4 controller to Xbox 360', text_color='#8b91a8',
                 font=ctk.CTkFont(family='Segoe UI', size=14)).pack(pady=(2, 14))

    card = ctk.CTkFrame(root, corner_radius=24, fg_color=CARD, width=320, height=170)
    card.pack(padx=30)
    card.pack_propagate(False)
    circle = ctk.CTkFrame(card, width=70, height=70, corner_radius=35,
                          fg_color=hexcolor(state['color']))
    circle.pack(pady=(20, 12))
    status = ctk.CTkLabel(card, text=state['status'], text_color='white', wraplength=290,
                          font=ctk.CTkFont(family='Segoe UI', size=14))
    status.pack()

    row = ctk.CTkFrame(root, fg_color='transparent')
    row.pack(pady=16)
    ctk.CTkButton(row, text='Start', command=start, width=150, height=42,
                  fg_color='#16a34a', hover_color='#15803d').pack(side='left', padx=6)
    ctk.CTkButton(row, text='Stop', command=stop, width=150, height=42,
                  fg_color='#dc2626', hover_color='#b91c1c').pack(side='left', padx=6)

    def on_color(_=None):
        state['color'] = [int(sr.get()), int(sg.get()), int(sb.get())]
        c = hexcolor(state['color'])
        circle.configure(fg_color=c)
        title.configure(text_color=c)
        send_report(state['color'])

    ctk.CTkLabel(root, text='Light bar color', text_color='#8b91a8').pack()
    sliders = []
    for i, name in enumerate(('Red', 'Green', 'Blue')):
        s = ctk.CTkSlider(root, from_=0, to=255, width=300, command=on_color)
        s.set(state['color'][i])
        s.pack(pady=6)
        sliders.append(s)
    sr, sg, sb = sliders

    def test_rumble():
        send_report(state['color'], 255, 255)
        root.after(500, lambda: send_report(state['color'], 0, 0))

    ctk.CTkButton(root, text='Test rumble', command=test_rumble, height=46,
                  width=320, corner_radius=14, fg_color='#2563eb',
                  font=ctk.CTkFont(family='Segoe UI', size=16, weight='bold')
                  ).pack(pady=20)

    def refresh():
        status.configure(text=state['status'])
        root.after(500, refresh)

    refresh()
    root.mainloop()
    state['stop'].set()


main()
