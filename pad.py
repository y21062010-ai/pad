import os, sys


def make_icon(path):
    from PIL import Image, ImageDraw
    img = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, 255, 255), radius=56, fill='#0f111a')
    body = '#2563eb'
    d.ellipse((28, 120, 98, 225), fill=body)
    d.ellipse((158, 120, 228, 225), fill=body)
    d.rounded_rectangle((36, 78, 220, 168), radius=40, fill=body)
    d.rounded_rectangle((100, 84, 156, 92), radius=4, fill='#93c5fd')
    d.rounded_rectangle((98, 98, 158, 126), radius=8, fill='#1d4ed8')
    d.rectangle((52, 118, 80, 128), fill='#0f111a')
    d.rectangle((61, 109, 71, 137), fill='#0f111a')
    for cx, cy in ((190, 110), (190, 136), (177, 123), (203, 123)):
        d.ellipse((cx - 6, cy - 6, cx + 6, cy + 6), fill='#0f111a')
    for cx in (108, 148):
        d.ellipse((cx - 12, 138, cx + 12, 162), fill='#1e3a8a')
    img.save(path, sizes=[(256, 256), (64, 64), (32, 32), (16, 16)])


if '--make-icon' in sys.argv:
    make_icon('pad.ico')
    sys.exit(0)

os.environ['SDL_JOYSTICK_HIDAPI'] = '1'
os.environ['SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS'] = '1'
import json, subprocess, tempfile, threading, time, webbrowser, zlib
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
import pygame
import hid
import vgamepad as vg

APP = 'PS Hub'
BG = '#0f111a'
CARD = '#1a1d2b'
OFF = '#3a3f5c'
EDGE = '#4b5170'
VIGEM_PAGE = 'https://github.com/nefarius/ViGEmBus/releases'
CONFIG = os.path.join(os.path.expanduser('~'), 'pshub.json')

COPYRIGHTS = [
    '\u00a9 2026 \u2726 Youssef Emad \u2726 \u2014 All rights reserved.',
    '\u00a9 2026 \u2726 \u064a\u0648\u0633\u0641 \u0639\u0645\u0627\u062f \u2726 \u2014 \u062c\u0645\u064a\u0639 \u0627\u0644\u062d\u0642\u0648\u0642 \u0645\u062d\u0641\u0648\u0638\u0629.',
    '\u00a9 2026 \u2726 Youssef Emad \u2726 \u2014 Tous droits r\u00e9serv\u00e9s.',
    '\u00a9 2026 \u2726 Youssef Emad \u2726 \u2014 Todos los derechos reservados.',
    '\u00a9 2026 \u2726 Youssef Emad \u2726 \u2014 Alle Rechte vorbehalten.',
]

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
         'live': {'idx': [], 'axes': [0, 0, 0, 0, -1, -1]}}


def load_config():
    try:
        with open(CONFIG) as f:
            data = json.load(f)
        state['color'] = data.get('color', state['color'])
        for k, v in data.get('map', {}).items():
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
        last_color = time.time()
        while not state['stop'].is_set():
            pygame.event.pump()
            if time.time() - last_color > 0.5:
                set_lightbar(state['color'])
                last_color = time.time()
            idx_down, wanted = [], set()
            for i, name in list(state['map'].items()):
                if i < real.get_numbuttons() and real.get_button(i):
                    idx_down.append(i)
                    if TARGETS.get(name):
                        wanted.add(TARGETS[name])
            for t in set(v for v in TARGETS.values() if v):
                b = getattr(B, 'XUSB_GAMEPAD_' + t)
                if t in wanted:
                    fake.press_button(button=b)
                else:
                    fake.release_button(button=b)
            axes = [0, 0, 0, 0, -1, -1]
            for i in range(min(6, real.get_numaxes())):
                axes[i] = real.get_axis(i)
            fake.left_joystick(stick(axes[0]), stick(-axes[1]))
            fake.right_joystick(stick(axes[2]), stick(-axes[3]))
            fake.left_trigger(trig(axes[4]))
            fake.right_trigger(trig(axes[5]))
            fake.update()
            state['live'] = {'idx': idx_down, 'axes': axes}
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


def build_controller(parent):
    cv = tk.Canvas(parent, width=370, height=270, bg=CARD, highlightthickness=0)
    items = {}
    SH = '#080910'

    def shapes(lst, fill, dx=0, dy=0, shrink=0):
        for kind, (x1, y1, x2, y2) in lst:
            c = (x1 + dx + shrink, y1 + dy + shrink, x2 + dx - shrink, y2 + dy - shrink)
            (cv.create_oval if kind == 'o' else cv.create_rectangle)(*c, fill=fill, outline='')

    body = [('o', (35, 105, 130, 245)), ('o', (240, 105, 335, 245)), ('r', (75, 75, 295, 175))]
    shapes(body, SH, 5, 8)
    shapes(body, '#1c1f33')
    shapes(body, '#2b2f45', -2, -3, 3)
    shapes(body, '#313552', -3, -5, 10)

    cv.create_rectangle(150, 84, 220, 114, fill='#14172a', outline='')
    cv.create_rectangle(152, 86, 218, 112, fill='#1f2336', outline=EDGE)
    lightbar = cv.create_rectangle(162, 77, 208, 81, fill=hexcolor(state['color']), outline='')

    def rbtn(idx, c):
        x1, y1, x2, y2 = c
        cv.create_rectangle(x1 + 2, y1 + 3, x2 + 2, y2 + 3, fill=SH, outline='')
        base = cv.create_rectangle(x1, y1, x2, y2, fill=OFF, outline=EDGE)
        shine = cv.create_line(x1 + 2, y1 + 2, x2 - 2, y1 + 2, fill='#6a7099', width=2)
        items[idx] = (base, shine)

    def cbtn(idx, cx, cy, r, label=''):
        cv.create_oval(cx - r + 2, cy - r + 4, cx + r + 2, cy + r + 4, fill=SH, outline='')
        base = cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=OFF, outline=EDGE)
        shine = cv.create_oval(cx - r + 4, cy - r + 3, cx - 1, cy - 3, fill='#5a6086', outline='')
        if label:
            cv.create_text(cx, cy + 1, text=label, fill='white', font=('Segoe UI Symbol', 10, 'bold'))
        items[idx] = (base, shine)

    rbtn(9, (70, 48, 135, 66))
    rbtn(10, (235, 48, 300, 66))
    rbtn(11, (96, 92, 108, 106))
    rbtn(12, (96, 124, 108, 138))
    rbtn(13, (80, 108, 94, 122))
    rbtn(14, (110, 108, 124, 122))
    rbtn(4, (128, 88, 138, 106))
    rbtn(6, (232, 88, 242, 106))
    cbtn(3, 268, 100, 10, '\u25b3')
    cbtn(1, 292, 122, 10, '\u25cb')
    cbtn(0, 268, 144, 10, '\u2715')
    cbtn(2, 244, 122, 10, '\u25a1')

    for cx in (130, 240):
        cv.create_oval(cx - 24, 175, cx + 24, 225, fill=SH, outline='')
    ring_l = cv.create_oval(106, 170, 154, 218, fill='#14172a', outline=EDGE, width=2)
    ring_r = cv.create_oval(216, 170, 264, 218, fill='#14172a', outline=EDGE, width=2)
    dot_l = cv.create_oval(122, 186, 138, 202, fill='#6a7099', outline='')
    dot_r = cv.create_oval(232, 186, 248, 202, fill='#6a7099', outline='')
    items[7] = (ring_l, None)
    items[8] = (ring_r, None)

    cv.create_rectangle(72, 18, 128, 46, fill='#14172a', outline=EDGE)
    cv.create_rectangle(242, 18, 298, 46, fill='#14172a', outline=EDGE)
    l2 = cv.create_rectangle(74, 45, 126, 45, fill='#3b82f6', outline='')
    r2 = cv.create_rectangle(244, 45, 296, 45, fill='#3b82f6', outline='')
    cv.create_text(100, 12, text='L2', fill='#8b91a8', font=('Segoe UI', 8))
    cv.create_text(270, 12, text='R2', fill='#8b91a8', font=('Segoe UI', 8))

    def update(live):
        color = hexcolor(state['color'])
        cv.itemconfig(lightbar, fill=color)
        down = set(live['idx'])
        for i, (base, shine) in items.items():
            on = i in down
            if base in (ring_l, ring_r):
                cv.itemconfig(base, fill=color if on else '#14172a')
            else:
                cv.itemconfig(base, fill=color if on else OFF)
            if shine:
                cv.itemconfig(shine, state='hidden' if on else 'normal')
        a = live['axes']
        for dot, cx, cy, ax, ay in ((dot_l, 130, 194, a[0], a[1]), (dot_r, 240, 194, a[2], a[3])):
            cv.coords(dot, cx + ax * 12 - 8, cy + ay * 12 - 8, cx + ax * 12 + 8, cy + ay * 12 + 8)
        for bar, x1, x2, v in ((l2, 74, 126, a[4]), (r2, 244, 296, a[5])):
            h = max(0, min(1, (v + 1) / 2)) * 26
            cv.coords(bar, x1, 45 - h, x2, 45)

    return cv, update


def main():
    load_config()
    ctk.set_appearance_mode('dark')
    root = ctk.CTk()
    root.title(APP)
    root.geometry('420x780')
    root.resizable(False, False)
    root.configure(fg_color=BG)
    try:
        ico = os.path.join(tempfile.gettempdir(), 'pshub.ico')
        make_icon(ico)
        root.after(300, lambda: root.iconbitmap(ico))
    except Exception:
        pass
    if not vigem_installed():
        if messagebox.askyesno('Driver missing',
                               'The ViGEmBus driver is not installed.\n'
                               'Open the download page now?'):
            webbrowser.open(VIGEM_PAGE)
        root.destroy()
        return

    title = ctk.CTkLabel(root, text=APP, text_color=hexcolor(state['color']),
                         font=ctk.CTkFont(family='Segoe UI', size=28, weight='bold'))
    title.pack(pady=(14, 0))
    ctk.CTkLabel(root, text='PS4 controller to Xbox 360', text_color='#8b91a8').pack()

    tabs = ctk.CTkTabview(root, fg_color=CARD, width=396, height=610)
    tabs.pack(padx=12, pady=8)
    t_main = tabs.add('Main')
    t_test = tabs.add('Test')
    t_edit = tabs.add('Edit')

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

    for i in range(3):
        s = ctk.CTkSlider(t_main, from_=0, to=255, width=300, command=on_color)
        s.set(state['color'][i])
        s.bind('<ButtonRelease-1>', lambda e: save_config())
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

    ctk.CTkLabel(t_test, text='Press any button on your controller',
                 text_color='#8b91a8').pack(pady=(8, 4))
    cv, update_controller = build_controller(t_test)
    cv.pack(pady=6)

    ctk.CTkLabel(t_edit, text='Choose what each button does', text_color='#8b91a8').pack(pady=6)
    sf = ctk.CTkScrollableFrame(t_edit, fg_color='transparent', width=340, height=440)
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

    footer = ctk.CTkLabel(root, text=COPYRIGHTS[0], text_color='#6b7190',
                          font=ctk.CTkFont(family='Segoe UI', size=11))
    footer.pack(pady=(0, 8))
    tick = {'n': 0}

    def refresh():
        status.configure(text=state['status'])
        note.configure(text=state['note'])
        update_controller(state['live'])
        tick['n'] += 1
        if tick['n'] % 80 == 0:
            footer.configure(text=COPYRIGHTS[(tick['n'] // 80) % len(COPYRIGHTS)])
        root.after(50, refresh)

    refresh()
    root.mainloop()
    state['stop'].set()


main()
