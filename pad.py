import os
os.environ['SDL_JOYSTICK_HIDAPI'] = '1'
os.environ['SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS'] = '1'
import json, subprocess, threading, time, webbrowser, zlib
from tkinter import messagebox
import customtkinter as ctk
import pygame
import hid
import vgamepad as vg

BG = '#0f111a'
CARD = '#1a1d2b'
VIGEM_PAGE = 'https://github.com/nefarius/ViGEmBus/releases'
CONFIG = os.path.join(os.path.expanduser('~'), 'padbridge.json')

SRC = {0: 'Cross', 1: 'Circle', 2: 'Square', 3: 'Triangle', 4: 'Share',
       6: 'Options', 7: 'L3', 8: 'R3', 9: 'L1', 10: 'R1',
       11: 'D-pad Up', 12: 'D-pad Down', 13: 'D-pad Left', 14: 'D-pad Right'}
TARGETS = {'A': 'A', 'B': 'B', 'X': 'X', 'Y': 'Y', 'Back': 'BACK', 'Start': 'START',
           'L3': 'LEFT_THUMB', 'R3': 'RIGHT_THUMB', 'LB': 'LEFT_SHOULDER',
           'RB': 'RIGHT_SHOULDER', 'Up': 'DPAD_UP', 'Down': 'DPAD_DOWN',
           'Left': 'DPAD_LEFT', 'Right': 'DPAD_RIGHT', 'None': None}
DEFAULT_MAP = {0: 'A', 1: 'B', 2: 'X', 3: 'Y', 4: 'Back', 6: 'Start', 7: 'L3',
               8: 'R3', 9: 'LB', 10: 'RB', 11: 'Up', 12: 'Down', 13: 'Left', 14: 'Right'}

state = {'status': 'Stopped', 'note': '', 'stop': threading.Event(), 'running': False,
         'real': None, 'color': [0, 80, 255], 'map': dict(DEFAULT_MAP),
         'live': {'pressed': [], 'axes': []}}


def load_config():
    try:
        with open(CONFIG) as f:
            data = json.load(f)
        state['color'] = data.get('color', state['color'])
        saved = data.get('map', {})
        for k, v in saved.items():
            if int(k) in SRC and v in TARGETS:
                state['map'][int(k)] = v
    except Exception:
        pass


def save_config():
    try:
        with open(CONFIG, 'w') as f:
            json.dump({'color': state['color'],
                       'map': {str(k): v for k, v in state['map'].items()}}, f)
    except Exception:
        pass


def hexcolor(c):
    return '#%02x%02x%02x' % tuple(c)


def vigem_installed():
    try:
        out = subprocess.run(['sc', 'query', 'ViGEmBus'], capture_output=True,
                             text=True, creationflags=0x08000000)
        return 'RUNNING' in out.stdout or 'STOPPED' in out.stdout
    except Exception:
        return False


def set_lightbar(color):
    found, last = 0, 'no device'
    for pid in (0x09CC, 0x05C4):
        for d in hid.enumerate(0x054C, pid):
            found += 1
            try:
                h = hid.device()
                h.open_path(d['path'])
                buf = bytearray(78)
                buf[0:11] = [0x11, 0xC0, 0xA0, 0xF7, 0x04, 0, 0, 0,
                             color[0], color[1], color[2]]
                crc = zlib.crc32(bytes([0xA2]) + bytes(buf[:74])) & 0xFFFFFFFF
                buf[74:78] = crc.to_bytes(4, 'little')
                n = h.write(bytes(buf))
                h.close()
                if n > 0:
                    state['note'] = ''
                    return True
                last = 'write returned %s' % n
            except Exception as e:
                last = repr(e)
    state['note'] = 'Light bar failed: %d devices, %s' % (found, last)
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
        set_lightbar(state['color'])
        fake = vg.VX360Gamepad()
        fake.update()
        state['status'] = 'Bridging: ' + real.get_name()
        B = vg.XUSB_BUTTON

        def on_rumble(client, target, large, small, led, user_data):
            real.rumble(large / 255, small / 255, 200)

        fake.register_notification(callback_function=on_rumble)
        while not state['stop'].is_set():
            pygame.event.pump()
            pressed_src = []
            wanted = set()
            for i, name in list(state['map'].items()):
                if i < real.get_numbuttons() and real.get_button(i):
                    pressed_src.append(SRC[i])
                    if TARGETS.get(name):
                        wanted.add(TARGETS[name])
            for t in set(v for v in TARGETS.values() if v):
                b = getattr(B, 'XUSB_GAMEPAD_' + t)
                if t in wanted:
                    fake.press_button(button=b)
                else:
                    fake.release_button(button=b)
            axes = [real.get_axis(i) for i in range(min(6, real.get_numaxes()))]
            while len(axes) < 6:
                axes.append(0)
            fake.left_joystick(stick(axes[0]), stick(-axes[1]))
            fake.right_joystick(stick(axes[2]), stick(-axes[3]))
            fake.left_trigger(trig(axes[4]))
            fake.right_trigger(trig(axes[5]))
            fake.update()
            state['live'] = {'pressed': pressed_src, 'axes': axes}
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


def start():
    if state['running']:
        return
    state['stop'].clear()
    threading.Thread(target=bridge, daemon=True).start()


def stop():
    state['stop'].set()


def main():
    load_config()
    ctk.set_appearance_mode('dark')
    root = ctk.CTk()
    root.title('Pad Bridge')
    root.geometry('420x720')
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
                         font=ctk.CTkFont(family='Segoe UI', size=28, weight='bold'))
    title.pack(pady=(16, 0))
    ctk.CTkLabel(root, text='PS4 controller to Xbox 360', text_color='#8b91a8').pack()

    tabs = ctk.CTkTabview(root, fg_color=CARD, width=390, height=600)
    tabs.pack(padx=14, pady=10)
    t_main = tabs.add('Main')
    t_test = tabs.add('Test')
    t_edit = tabs.add('Edit')

    # ---- Main
    circle = ctk.CTkFrame(t_main, width=70, height=70, corner_radius=35,
                          fg_color=hexcolor(state['color']))
    circle.pack(pady=(14, 8))
    status = ctk.CTkLabel(t_main, text=state['status'], wraplength=340)
    status.pack()
    note = ctk.CTkLabel(t_main, text='', text_color='#f5a623', wraplength=340)
    note.pack(pady=4)
    row = ctk.CTkFrame(t_main, fg_color='transparent')
    row.pack(pady=8)
    ctk.CTkButton(row, text='Start', command=start, width=140, height=40,
                  fg_color='#16a34a', hover_color='#15803d').pack(side='left', padx=5)
    ctk.CTkButton(row, text='Stop', command=stop, width=140, height=40,
                  fg_color='#dc2626', hover_color='#b91c1c').pack(side='left', padx=5)

    ctk.CTkLabel(t_main, text='Light bar color', text_color='#8b91a8').pack(pady=(10, 0))
    sliders = []

    def on_color(_=None):
        state['color'] = [int(s.get()) for s in sliders]
        c = hexcolor(state['color'])
        circle.configure(fg_color=c)
        title.configure(text_color=c)
        set_lightbar(state['color'])

    def on_color_done(_=None):
        save_config()

    for i in range(3):
        s = ctk.CTkSlider(t_main, from_=0, to=255, width=300, command=on_color)
        s.set(state['color'][i])
        s.bind('<ButtonRelease-1>', on_color_done)
        s.pack(pady=6)
        sliders.append(s)

    def test_rumble():
        r = state['real']
        if r is None:
            state['note'] = 'Press Start and connect the controller first'
            return
        try:
            r.rumble(1.0, 1.0, 500)
        except Exception as e:
            state['note'] = 'Rumble failed: ' + repr(e)

    ctk.CTkButton(t_main, text='Test rumble', command=test_rumble, height=44, width=300,
                  fg_color='#2563eb').pack(pady=20)

    # ---- Test
    ctk.CTkLabel(t_test, text='Press buttons on the controller', text_color='#8b91a8').pack(pady=10)
    pressed_lbl = ctk.CTkLabel(t_test, text='-', font=ctk.CTkFont(size=18, weight='bold'),
                               wraplength=340, text_color=hexcolor(state['color']))
    pressed_lbl.pack(pady=10)
    axes_lbl = ctk.CTkLabel(t_test, text='', justify='left', font=ctk.CTkFont(family='Consolas', size=14))
    axes_lbl.pack(pady=10)

    # ---- Edit
    ctk.CTkLabel(t_edit, text='Choose what each button does', text_color='#8b91a8').pack(pady=6)
    sf = ctk.CTkScrollableFrame(t_edit, fg_color='transparent', width=340, height=470)
    sf.pack()

    def make_cb(idx):
        def cb(choice):
            state['map'][idx] = choice
            save_config()
        return cb

    for idx, name in SRC.items():
        r = ctk.CTkFrame(sf, fg_color='transparent')
        r.pack(fill='x', pady=3)
        ctk.CTkLabel(r, text=name, width=130, anchor='w').pack(side='left')
        m = ctk.CTkOptionMenu(r, values=list(TARGETS.keys()), command=make_cb(idx), width=140)
        m.set(state['map'][idx])
        m.pack(side='left')

    def reset_map():
        state['map'] = dict(DEFAULT_MAP)
        save_config()
        messagebox.showinfo('Reset', 'Mapping reset. Reopen the app to see it.')

    ctk.CTkButton(t_edit, text='Reset to default', command=reset_map,
                  fg_color='#475569').pack(pady=8)

    def refresh():
        status.configure(text=state['status'])
        note.configure(text=state['note'])
        live = state['live']
        pressed_lbl.configure(text=', '.join(live['pressed']) or '-')
        names = ['Left X', 'Left Y', 'Right X', 'Right Y', 'L2', 'R2']
        axes_lbl.configure(text='\n'.join('%-8s %+.2f' % (n, v)
                                          for n, v in zip(names, live['axes'])))
        root.after(100, refresh)

    refresh()
    root.mainloop()
    state['stop'].set()


main()
