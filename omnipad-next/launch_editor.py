"""Configure an application, browser URL or GIMP source image as a pad action."""
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from uuid import uuid4
from launch_actions import MODES,BROWSERS,detected_gimp,launcher_command,launch_entry

class LaunchEditor(tk.Toplevel):
    def __init__(self,app,on_save,entry=None):
        super().__init__(app.root)
        self.title('App, URL oder Vorlage öffnen');self.transient(app.root)
        self.geometry('660x570');self.minsize(580,520)
        self.on_save=on_save;self.identifier=entry['id'] if entry else uuid4().hex
        config=entry.get('launcher',{}) if entry else {}
        self.name=tk.StringVar(value=entry['name'] if entry else '')
        self.mode=tk.StringVar(value=MODES[config.get('mode','url')])
        self.previous_mode=config.get('mode','url')
        self.programs={self.previous_mode:config.get('program','')}
        self.target=tk.StringVar(value=config.get('target',''))
        self.program=tk.StringVar(value=config.get('program',''))
        browser=next((name for name,exe in BROWSERS.items() if exe==self.program.get()),'Eigener Browser') if config.get('mode','url')=='url' else 'Standardbrowser'
        self.browser=tk.StringVar(value=browser)
        self.arguments=tk.StringVar(value=config.get('arguments',''))
        self.wait=tk.StringVar(value=str(config.get('wait_ms',800)))
        self.as_new=tk.BooleanVar(value=config.get('as_new',True))
        self.sd=tk.BooleanVar(value=entry.get('storage','sd')=='sd' if entry else True)
        self.preview=tk.StringVar()
        body=app.card(self);body.pack(fill='both',expand=True);body.grid_columnconfigure(1,weight=1)
        ttk.Label(body,text='Vorbelegung').grid(row=0,column=0,sticky='w',pady=6)
        self.preset=ttk.Combobox(body,values=('Eigene Aktion','Google Fotos in Chrome','Rechner','GIMP-Vorlage','Dell Fn-Lock umschalten'),state='readonly')
        self.preset.set('Eigene Aktion');self.preset.grid(row=0,column=1,sticky='ew',pady=6)
        self.preset.bind('<<ComboboxSelected>>',lambda _:self.use_preset(self.preset.get()))
        self.field(body,1,'Name',self.name)
        ttk.Label(body,text='Aktion').grid(row=2,column=0,sticky='w',pady=6)
        self.mode_picker=ttk.Combobox(body,textvariable=self.mode,values=tuple(MODES.values()),state='readonly')
        self.mode_picker.grid(row=2,column=1,sticky='ew',pady=6)
        self.mode_picker.bind('<<ComboboxSelected>>',lambda _:self.refresh_mode())
        self.target_label=ttk.Label(body,text='Webadresse');self.target_label.grid(row=3,column=0,sticky='w',pady=6)
        row=ttk.Frame(body);row.grid(row=3,column=1,sticky='ew',pady=6);row.columnconfigure(0,weight=1)
        ttk.Entry(row,textvariable=self.target).grid(row=0,column=0,sticky='ew')
        self.target_browse=ttk.Button(row,text='Auswählen …',command=self.browse_target);self.target_browse.grid(row=0,column=1,padx=(6,0))
        self.browser_label=ttk.Label(body,text='Browser');self.browser_label.grid(row=4,column=0,sticky='w',pady=6)
        self.browser_picker=ttk.Combobox(body,textvariable=self.browser,values=tuple(BROWSERS),state='readonly')
        self.browser_picker.grid(row=4,column=1,sticky='ew',pady=6)
        self.browser_picker.bind('<<ComboboxSelected>>',lambda _:self.change_browser())
        self.program_label=ttk.Label(body,text='Programm');self.program_label.grid(row=5,column=0,sticky='w',pady=6)
        self.program_row=ttk.Frame(body);self.program_row.grid(row=5,column=1,sticky='ew',pady=6);self.program_row.columnconfigure(0,weight=1)
        ttk.Entry(self.program_row,textvariable=self.program).grid(row=0,column=0,sticky='ew')
        ttk.Button(self.program_row,text='Auswählen …',command=self.browse_program).grid(row=0,column=1,padx=(6,0))
        self.args_label=ttk.Label(body,text='Parameter');self.args_label.grid(row=6,column=0,sticky='w',pady=6)
        self.args_entry=ttk.Entry(body,textvariable=self.arguments);self.args_entry.grid(row=6,column=1,sticky='ew',pady=6)
        self.new_check=ttk.Checkbutton(body,text='Vorlage als neues Bild öffnen (Original bleibt erhalten)',variable=self.as_new)
        self.new_check.grid(row=7,column=0,columnspan=2,sticky='w',pady=6)
        ttk.Label(body,text='Wartezeit (ms)').grid(row=8,column=0,sticky='w',pady=6)
        ttk.Spinbox(body,from_=200,to=5000,increment=100,textvariable=self.wait).grid(row=8,column=1,sticky='w',pady=6)
        ttk.Checkbutton(body,text='Auf SD-Karte speichern',variable=self.sd).grid(row=9,column=0,columnspan=2,sticky='w',pady=6)
        ttk.Label(body,text='Windows öffnet den Ausführen-Dialog und gibt den folgenden Aufruf ein. '
                  'Deutsches Tastaturlayout; währenddessen keine anderen Tasten halten. '
                  'Bei langsamem Öffnen die Wartezeit erhöhen.',wraplength=570).grid(row=10,column=0,columnspan=2,sticky='ew',pady=8)
        ttk.Label(body,text='Aufruf zur Kontrolle:').grid(row=11,column=0,columnspan=2,sticky='w')
        ttk.Entry(body,textvariable=self.preview,state='readonly').grid(row=12,column=0,columnspan=2,sticky='ew',pady=6)
        footer=ttk.Frame(body);footer.grid(row=13,column=0,columnspan=2,sticky='ew',pady=10)
        ttk.Button(footer,text='Abbrechen',command=self.destroy).pack(side='right')
        ttk.Button(footer,text='Übernehmen',command=self.save).pack(side='right',padx=6)
        for var in (self.target,self.program,self.arguments,self.wait,self.as_new):var.trace_add('write',lambda *_:self.update_preview())
        self.refresh_mode();self.grab_set()

    def field(self,body,row,label,variable):
        ttk.Label(body,text=label).grid(row=row,column=0,sticky='w',pady=6)
        ttk.Entry(body,textvariable=variable).grid(row=row,column=1,sticky='ew',pady=6)

    def config(self):
        mode=next(k for k,v in MODES.items() if v==self.mode.get())
        try:wait=int(self.wait.get())
        except ValueError:raise ValueError('Bitte eine Wartezeit in Millisekunden eingeben.') from None
        if mode=='url' and self.browser.get()!='Standardbrowser' and not self.program.get().strip():
            raise ValueError('Bitte das Browserprogramm auswählen oder Standardbrowser wählen.')
        return {'version':1,'mode':mode,'target':self.target.get().strip(),
                'program':self.program.get().strip() if mode=='gimp' or mode=='url' and self.browser.get()!='Standardbrowser' else '',
                'arguments':self.arguments.get() if mode=='app' else '',
                'as_new':self.as_new.get(),'wait_ms':wait}

    def refresh_mode(self):
        mode=next(k for k,v in MODES.items() if v==self.mode.get())
        if mode!=self.previous_mode:
            self.programs[self.previous_mode]=self.program.get()
            if mode=='gimp':self.program.set(self.programs.get(mode) or detected_gimp())
            elif mode=='url':self.program.set(self.programs.get(mode,BROWSERS.get(self.browser.get()) or ''))
            self.previous_mode=mode
        self.target_label.configure(text={'url':'Webadresse','app':'Programm / Befehl','gimp':'Vorlagendatei'}[mode])
        for widget in (self.browser_label,self.browser_picker):
            widget.grid() if mode=='url' else widget.grid_remove()
        self.target_browse.grid_remove() if mode=='url' else self.target_browse.grid()
        for widget in (self.args_label,self.args_entry):widget.grid() if mode=='app' else widget.grid_remove()
        self.new_check.grid() if mode=='gimp' else self.new_check.grid_remove()
        if mode=='gimp' and not self.program.get():self.program.set(detected_gimp())
        show_program=mode=='gimp' or mode=='url' and self.browser.get()!='Standardbrowser'
        self.program_label.configure(text='GIMP-Programm' if mode=='gimp' else 'Browserprogramm')
        for widget in (self.program_label,self.program_row):widget.grid() if show_program else widget.grid_remove()
        self.update_preview()

    def change_browser(self):
        program=BROWSERS[self.browser.get()]
        if program is not None:self.program.set(program)
        self.refresh_mode()

    def use_preset(self,name):
        self.programs[self.previous_mode]=self.program.get()
        if name=='Google Fotos in Chrome':
            self.previous_mode='url'
            self.name.set(name);self.mode.set(MODES['url']);self.target.set('https://photos.google.com/')
            self.browser.set('Google Chrome');self.program.set('chrome.exe')
        elif name=='Rechner':
            self.previous_mode='app'
            self.name.set(name);self.mode.set(MODES['app']);self.target.set('calc.exe');self.arguments.set('')
        elif name=='GIMP-Vorlage':
            self.previous_mode='gimp'
            self.name.set(name);self.mode.set(MODES['gimp']);self.target.set('');self.program.set(detected_gimp());self.as_new.set(True)
        elif name=='Dell Fn-Lock umschalten':
            self.previous_mode='app'
            self.name.set(name);self.mode.set(MODES['app']);self.target.set('schtasks /run /tn "DellFnLockToggle"');self.arguments.set('')
        self.refresh_mode()

    def update_preview(self):
        try:self.preview.set(launcher_command(self.config()))
        except ValueError as error:self.preview.set(str(error))

    def browse_target(self):
        gimp=self.mode.get()==MODES['gimp']
        filetypes=([('GIMP-Bilder','*.xcf'),('Alle Dateien','*.*')] if gimp else
                   [('Programme, Skripte & HTML','*.exe;*.py;*.pyw;*.cmd;*.bat;*.html;*.htm'),
                    ('Programme','*.exe'),
                    ('Python-Skripte','*.py;*.pyw'),
                    ('CMD- & Batch-Dateien','*.cmd;*.bat'),
                    ('HTML-Dateien','*.html;*.htm'),
                    ('Alle Dateien','*.*')])
        filename=filedialog.askopenfilename(parent=self,title='GIMP-Vorlagendatei' if gimp else 'Programm, Skript oder HTML auswählen',
                      filetypes=filetypes)
        if filename:self.target.set(filename)

    def browse_program(self):
        filename=filedialog.askopenfilename(parent=self,title='Programm auswählen',filetypes=[('Programme','*.exe'),('Alle Dateien','*.*')])
        if filename:
            self.program.set(filename)
            if self.mode.get()==MODES['url']:self.browser.set('Eigener Browser')

    def save(self):
        name=self.name.get().strip()
        if not name:messagebox.showerror(self.title(),'Bitte einen Namen eingeben.',parent=self);return
        try:entry=launch_entry(self.identifier,name,self.config(),'sd' if self.sd.get() else 'internal')
        except ValueError as error:messagebox.showerror(self.title(),str(error),parent=self);return
        if self.on_save(entry) is not False:self.destroy()
