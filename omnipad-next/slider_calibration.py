"""Capture the two real slider end stops without sending slider host actions."""
from collections import deque
from statistics import median
import tkinter as tk
from tkinter import ttk,messagebox
from slider_settings import calibration

class SliderCalibration(tk.Toplevel):
    def __init__(self,app):
        super().__init__(app.root);self.app=app;self.title('Regler kalibrieren');self.transient(app.root)
        self.geometry('570x360');self.minsize(530,340)
        self.points={};self.samples=deque(maxlen=7);self.ready=False
        self.reading=tk.StringVar(value='Warte auf Regler-Messwerte …')
        self.bottom=tk.StringVar(value='Noch nicht erfasst');self.top=tk.StringVar(value='Noch nicht erfasst')
        body=app.card(self);body.pack(fill='both',expand=True)
        ttk.Label(body,text='Regler bis zum unteren Anschlag bewegen, kurz ruhig halten und erfassen. '
                  'Danach den oberen Anschlag genauso erfassen. Währenddessen sind die Regleraktionen pausiert.',wraplength=510).pack(anchor='w',pady=(0,12))
        ttk.Label(body,textvariable=self.reading).pack(anchor='w',pady=8)
        self.buttons=[]
        for key,label,value in (('bottom','Unteren Anschlag erfassen',self.bottom),('top','Oberen Anschlag erfassen',self.top)):
            row=ttk.Frame(body);row.pack(fill='x',pady=8)
            button=ttk.Button(row,text=label,command=lambda k=key:self.capture(k),state='disabled')
            button.pack(side='left');self.buttons.append(button)
            ttk.Label(row,textvariable=value).pack(side='left',padx=12)
        ttk.Label(body,text='Gilt für alle Layer im App-Profil und für den festen Firmware-Export. '
                  'Erst „Belegung speichern & aktivieren“ überträgt die Kalibrierung auf das Pad.',wraplength=510).pack(anchor='w',pady=10)
        row=ttk.Frame(body);row.pack(fill='x',side='bottom',pady=6)
        ttk.Button(row,text='Abbrechen',command=self.destroy).pack(side='right')
        self.apply_button=ttk.Button(row,text='Kalibrierung übernehmen',command=self.apply,state='disabled');self.apply_button.pack(side='right',padx=6)
        ttk.Button(row,text='Standardwerte',command=self.defaults).pack(side='left')
        app.usb.calibrating=True
        self.observe(getattr(app,'slider_inputs',None));self.grab_set()

    def observe(self,inputs):
        self.ready=bool(inputs is not None and inputs.slider_raw is not None and inputs.slider_valid and inputs.slider_calibrating)
        for button in self.buttons:button.configure(state='normal' if self.ready else 'disabled')
        if self.ready:
            self.samples.append(inputs.slider_raw)
            self.reading.set(f'ADC: {inputs.slider_raw} · bisherige Position: {inputs.slider_percent} % · Regleraktionen pausiert')
        else:
            self.samples.clear()
            self.reading.set('Für Messwerte wird eine Verbindung mit der neuen Firmware benötigt.')
        self.apply_button.configure(state='normal' if self.ready and len(self.points)==2 else 'disabled')

    def capture(self,point):
        if not self.ready or not self.samples:return
        if max(self.samples)-min(self.samples)>12:
            messagebox.showinfo('Regler kalibrieren','Den Regler am Anschlag kurz ruhig halten, dann erneut erfassen.',parent=self);return
        self.points[point]=round(median(self.samples))
        (self.bottom if point=='bottom' else self.top).set(f"ADC {self.points[point]}")
        self.apply_button.configure(state='normal' if len(self.points)==2 else 'disabled')

    def apply(self):
        if not self.ready or len(self.points)!=2:return
        try:config=calibration(self.points['bottom'],self.points['top'])
        except ValueError as error:messagebox.showerror('Regler kalibrieren',str(error),parent=self);return
        self.store(config)

    def defaults(self):self.store({'minimum':0,'maximum':1023,'reverse':False})

    def store(self,config):
        self.app.project['slider_calibration']=config;self.app.mark_changed()
        self.app.status.set('Reglerkalibrierung übernommen. Belegung speichern & aktivieren überträgt sie auf das Pad.')
        self.destroy()

    def destroy(self):
        self.app.usb.calibrating=False
        if getattr(self.app,'slider_dialog',None) is self:self.app.slider_dialog=None
        super().destroy()
