"""Drag actions into an editable, ordered macro strip without executing them."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
from uuid import uuid4
from key_actions import (project_actions,DEFAULT_ACTION,SHORTCUTS,MEDIA,MOUSE,SYSTEM_ACTIONS,PREVIOUS_LAYER_ACTION,compile_entry)
from workflow import workflow_entry,block_label,move_block

class WorkflowEditor(tk.Toplevel):
    CARD=148
    def __init__(self,app,on_save,entry=None):
        super().__init__(app.root);self.app=app;self.on_save=on_save
        self.title('Erweitertes Makro · Ablaufeditor');self.geometry('1080x680');self.minsize(900,600);self.transient(app.root)
        self.identifier=entry['id'] if entry else uuid4().hex
        self.blocks=deepcopy(entry['workflow']['blocks']) if entry else []
        self.selected=0 if self.blocks else None;self.history=[];self.drag=None;self.palette={}
        self.codes=project_actions(app.project['layers'])
        self.choices={}
        for action,code in self.codes.items():
            if action==DEFAULT_ACTION:continue
            label=action
            for prefix in ('Layer: ','Momentary Layer: '):
                if action.startswith(prefix):label=prefix+next(l['name'] for l in app.project['layers'] if l['id']==action[len(prefix):])
            self.choices[label]=action
        self.name=tk.StringVar(value=entry['name'] if entry else 'Neuer Ablauf')
        self.sd=tk.BooleanVar(value=entry.get('storage','sd')=='sd' if entry else True)
        self.search=tk.StringVar();self.status=tk.StringVar();self.detail=tk.StringVar();self.repeat=tk.StringVar(value='1')
        body=app.card(self);body.pack(fill='both',expand=True)
        top=ttk.Frame(body);top.pack(fill='x',pady=(0,12))
        ttk.Label(top,text='Name').pack(side='left');ttk.Entry(top,textvariable=self.name).pack(side='left',fill='x',expand=True,padx=8)
        ttk.Checkbutton(top,text='Auf SD-Karte speichern',variable=self.sd).pack(side='right')
        panes=ttk.Panedwindow(body,orient='horizontal');panes.pack(fill='both',expand=True)
        left=ttk.Frame(panes);right=ttk.Frame(panes);panes.add(left,weight=1);panes.add(right,weight=3)
        ttk.Label(left,text='Aktionen suchen und in die Leiste ziehen').pack(anchor='w')
        ttk.Entry(left,textvariable=self.search).pack(fill='x',pady=6)
        treeframe=ttk.Frame(left);treeframe.pack(fill='both',expand=True)
        self.source=ttk.Treeview(treeframe,show='tree',selectmode='browse',height=16)
        bar=ttk.Scrollbar(treeframe,command=self.source.yview);self.source.configure(yscrollcommand=bar.set)
        self.source.pack(side='left',fill='both',expand=True);bar.pack(side='right',fill='y')
        self.source.bind('<ButtonPress-1>',self.source_press)
        self.source.bind('<B1-Motion>',self.drag_motion)
        self.source.bind('<ButtonRelease-1>',self.drag_release)
        self.source.bind('<Double-Button-1>',lambda _:self.add_palette_selection())
        ttk.Button(left,text='Auswahl hinzufügen →',command=self.add_palette_selection).pack(fill='x',pady=6)
        ttk.Label(right,text='Ablauf · Schritte ziehen, um die Reihenfolge zu ändern').pack(anchor='w')
        self.strip=tk.Canvas(right,height=136,bg='#182532',highlightthickness=0,xscrollincrement=self.CARD)
        self.strip.pack(fill='x',pady=(8,0))
        scroll=ttk.Scrollbar(right,orient='horizontal',command=self.strip.xview);scroll.pack(fill='x');self.strip.configure(xscrollcommand=scroll.set)
        self.strip.bind('<ButtonPress-1>',self.card_press)
        self.strip.bind('<B1-Motion>',self.drag_motion)
        self.strip.bind('<ButtonRelease-1>',self.drag_release)
        self.strip.bind('<Double-Button-1>',lambda _:self.edit_block())
        self.strip.bind('<Delete>',lambda _:self.remove())
        buttons=ttk.Frame(right);buttons.pack(fill='x',pady=10)
        for text,command in (('←',lambda:self.move(-1)),('→',lambda:self.move(1)),('Bearbeiten',self.edit_block),
                             ('Duplizieren',self.duplicate),('Entfernen',self.remove),('Rückgängig',self.undo)):
            ttk.Button(buttons,text=text,command=command).pack(side='left',padx=(0,4))
        add=ttk.Frame(right);add.pack(fill='x',pady=4)
        for text,command in (('Text-Snippet',lambda:self.new_entry('text')),('Makroaufnahme',lambda:self.new_entry('macro')),
                             ('App / URL / Vorlage',lambda:self.new_entry('launch')),('Pause',self.add_pause)):
            ttk.Button(add,text=text,command=command).pack(side='left',padx=(0,4))
        from app import ScrollFrame
        self.details_scroll=ScrollFrame(right);self.details_scroll.pack(fill='both',expand=True)
        details=self.details_scroll.body
        ttk.Label(details,textvariable=self.detail,wraplength=520).pack(anchor='w',pady=(10,6))
        repeats=ttk.Frame(details);repeats.pack(fill='x')
        ttk.Label(repeats,text='Schritt wiederholen').pack(side='left')
        ttk.Spinbox(repeats,from_=1,to=100,textvariable=self.repeat,width=5).pack(side='left',padx=6)
        ttk.Button(repeats,text='Übernehmen',command=self.apply_repeat).pack(side='left')
        ttk.Label(details,text='Bibliotheksschritte werden als bearbeitbare Kopien eingefügt. '
                  'Nach dem Öffnen einer App bei Bedarf eine Pause hinzufügen. '
                  'Menü-, Tester-, USB- und Freigabeaktionen beenden die Wiedergabe und gehören ans Ende.',wraplength=620).pack(anchor='w',pady=12)
        ttk.Label(details,textvariable=self.status,wraplength=520).pack(anchor='w',pady=8)
        self.details_scroll.bind_contents()
        footer=ttk.Frame(body);footer.pack(fill='x',side='bottom',before=panes,pady=(12,0))
        ttk.Button(footer,text='Abbrechen',command=self.destroy).pack(side='right')
        self.save_button=ttk.Button(footer,text='Ablauf übernehmen',command=self.save)
        self.save_button.pack(side='right',padx=6)
        self.search.trace_add('write',lambda *_:self.populate())
        self.populate();self.render();self.grab_set()

    def populate(self):
        self.source.delete(*self.source.get_children());self.palette={};query=self.search.get().casefold()
        groups={}
        def add(group,label,block):
            if query not in label.casefold():return
            if group not in groups:groups[group]=self.source.insert('','end',text=group,open=True)
            iid=self.source.insert(groups[group],'end',text=label);self.palette[iid]=block
        for label,action in self.choices.items():
            group=('Shortcuts' if action in SHORTCUTS else 'Layerwechsel' if action.startswith(('Layer: ','Momentary Layer: ')) or action==PREVIOUS_LAYER_ACTION else
                   'Maus' if action in MOUSE else 'Medien' if action in MEDIA else 'System' if action in SYSTEM_ACTIONS else 'Tasten und Aktionen')
            add(group,label,{'type':'action','action':action,'code':self.codes[action],'operation':'down' if action.startswith('Momentary Layer: ') else 'tap'})
        for entry in self.app.project.get('library',[]):
            if entry['id']==self.identifier:continue
            group='Öffnen' if 'launcher' in entry else 'Erweiterte Makros' if 'workflow' in entry else 'Text-Snippets' if entry['kind']=='text' else 'Makroaufnahmen'
            add(group,entry['name'],{'type':'entry','entry':deepcopy(entry)})

    def remember(self):self.history.append(deepcopy(self.blocks));self.history=self.history[-30:]
    def insert_block(self,block,index=None):
        self.remember();index=len(self.blocks) if index is None else max(0,min(index,len(self.blocks)))
        self.blocks.insert(index,deepcopy(block));self.selected=index;self.render()
    def add_palette_selection(self):
        selection=self.source.selection()
        if selection and selection[0] in self.palette:self.insert_block(self.palette[selection[0]])
        return 'break'
    def source_press(self,event):
        iid=self.source.identify_row(event.y)
        self.drag=('palette',deepcopy(self.palette[iid])) if iid in self.palette else None
    def card_press(self,event):
        index=int(self.strip.canvasx(event.x)//self.CARD)
        if 0<=index<len(self.blocks):self.selected=index;self.drag=('card',index);self.render();self.strip.focus_set()
        else:self.drag=None
    def drop_index(self,x_root):return max(0,min(len(self.blocks),int((self.strip.canvasx(x_root-self.strip.winfo_rootx())+self.CARD/2)//self.CARD)))
    def inside(self,event):return (self.strip.winfo_rootx()<=event.x_root<self.strip.winfo_rootx()+self.strip.winfo_width() and
                                  self.strip.winfo_rooty()<=event.y_root<self.strip.winfo_rooty()+self.strip.winfo_height())
    def drag_motion(self,event):
        self.strip.delete('drop')
        if self.drag and self.inside(event):
            if event.x_root>self.strip.winfo_rootx()+self.strip.winfo_width()-24:self.strip.xview_scroll(1,'units')
            elif event.x_root<self.strip.winfo_rootx()+24:self.strip.xview_scroll(-1,'units')
            x=self.drop_index(event.x_root)*self.CARD+2;self.strip.create_line(x,4,x,125,fill='#FFD782',width=3,tags='drop')
    def drag_release(self,event):
        drag,self.drag=self.drag,None;self.strip.delete('drop')
        if not drag or not self.inside(event):return
        index=self.drop_index(event.x_root)
        if drag[0]=='palette':self.insert_block(drag[1],index)
        else:
            source=drag[1];destination=index-(1 if index>source else 0)
            destination=max(0,min(destination,len(self.blocks)-1))
            if destination!=source:self.remember();self.selected=move_block(self.blocks,source,destination);self.render()
    def label(self,block):
        block=deepcopy(block)
        if block.get('type')=='action':block['action']=next((label for label,action in self.choices.items() if action==block['action']),block['action'])
        return block_label(block)
    def render(self):
        self.strip.delete('all')
        for i,block in enumerate(self.blocks):
            x=i*self.CARD+4;selected=i==self.selected
            self.strip.create_rectangle(x,10,x+self.CARD-10,116,fill='#365E62' if selected else '#263C4E',outline='#67B5A9' if selected else '#486175',width=2)
            self.strip.create_text(x+9,23,text=str(i+1),fill='#A3B5C4',anchor='nw')
            self.strip.create_text(x+9,48,text=self.label(block),fill='#F3F6F8',anchor='nw',width=self.CARD-30,font=('Segoe UI',9))
        self.strip.configure(scrollregion=(0,0,max(self.CARD,len(self.blocks)*self.CARD),136))
        if self.selected is not None and self.blocks:
            self.detail.set(f'Schritt {self.selected+1}: '+self.label(self.blocks[self.selected]))
            self.repeat.set(str(self.blocks[self.selected].get('repeat',1)))
        else:self.detail.set('Aktionen per Drag-and-drop oder Doppelklick hinzufügen.')
        try:
            entry=workflow_entry(self.identifier,self.name.get() or 'Entwurf',self.blocks,'sd',self.codes)
            self.status.set(f'{len(self.blocks)} Schritte · {len(compile_entry(entry))} Byte. Bereit zum Speichern.')
        except ValueError as error:self.status.set('Entwurf: '+str(error))
    def move(self,delta):
        if self.selected is None:return
        target=self.selected+delta
        if 0<=target<len(self.blocks):self.remember();self.selected=move_block(self.blocks,self.selected,target);self.render()
    def remove(self):
        if self.selected is None:return
        self.remember();self.blocks.pop(self.selected);self.selected=min(self.selected,len(self.blocks)-1) if self.blocks else None;self.render()
    def duplicate(self):
        if self.selected is not None:self.insert_block(self.blocks[self.selected],self.selected+1)
    def undo(self):
        if self.history:self.blocks=self.history.pop();self.selected=0 if self.blocks else None;self.render()
    def apply_repeat(self):
        if self.selected is None:return
        try:value=int(self.repeat.get())
        except ValueError:value=0
        if not 1<=value<=100:messagebox.showerror('Wiederholungen','Bitte 1 bis 100 eingeben.',parent=self);return
        self.remember();self.blocks[self.selected]['repeat']=value;self.render()
    def add_pause(self):
        value=simpledialog.askinteger('Pause','Pause in Millisekunden:',initialvalue=500,minvalue=1,maxvalue=60000,parent=self)
        if value is not None:self.insert_block({'type':'pause','ms':value})
    def watch_child(self,window):
        def closed(event):
            if event.widget is window and self.winfo_exists():self.grab_set()
        window.bind('<Destroy>',closed,add='+')
    def new_entry(self,kind):
        def store(entry):self.insert_block({'type':'entry','entry':entry})
        if kind=='launch':
            from launch_editor import LaunchEditor
            window=LaunchEditor(self.app,store)
        else:
            from library_editor import LibraryEditor
            window=LibraryEditor(self.app,kind,store)
        self.watch_child(window)
    def edit_block(self):
        if self.selected is None:return
        index=self.selected;block=self.blocks[index]
        if block['type']=='pause':
            value=simpledialog.askinteger('Pause','Pause in Millisekunden:',initialvalue=block['ms'],minvalue=1,maxvalue=60000,parent=self)
            if value is not None:self.remember();block['ms']=value;self.render()
        elif block['type']=='entry':
            entry=deepcopy(block['entry'])
            def replace(value):self.remember();self.blocks[index]['entry']=deepcopy(value);self.render()
            if 'workflow' in entry:window=WorkflowEditor(self.app,replace,entry)
            elif 'launcher' in entry:
                from launch_editor import LaunchEditor
                window=LaunchEditor(self.app,replace,entry)
            else:
                from library_editor import LibraryEditor
                window=LibraryEditor(self.app,entry['kind'],replace,entry)
            self.watch_child(window)
        else:self.edit_action(index)
    def edit_action(self,index):
        block=self.blocks[index];dialog=tk.Toplevel(self);dialog.title('Aktion im Ablauf');dialog.transient(self)
        value=tk.StringVar(value=next((label for label,action in self.choices.items() if action==block['action']),block['action']))
        operation=tk.StringVar(value={'tap':'Ausführen','down':'Drücken / halten','up':'Loslassen'}[block.get('operation','tap')])
        ttk.Label(dialog,text='Aktion').pack(anchor='w',padx=14,pady=8)
        ttk.Combobox(dialog,textvariable=value,values=tuple(self.choices),state='readonly',width=50).pack(padx=14,pady=6)
        ttk.Combobox(dialog,textvariable=operation,values=('Ausführen','Drücken / halten','Loslassen'),state='readonly').pack(fill='x',padx=14,pady=6)
        ttk.Label(dialog,text='Halten benötigt später einen passenden Loslassen-Schritt.',wraplength=420).pack(padx=14,pady=8)
        def apply():
            if value.get() not in self.choices:return
            action=self.choices[value.get()];self.remember();block.update(action=action,code=self.codes[action],operation={'Ausführen':'tap','Drücken / halten':'down','Loslassen':'up'}[operation.get()]);self.render();dialog.destroy()
        ttk.Button(dialog,text='Übernehmen',command=apply).pack(pady=12);dialog.grab_set();self.watch_child(dialog)
    def save(self):
        name=self.name.get().strip()
        if not name:messagebox.showerror(self.title(),'Bitte einen Namen eingeben.',parent=self);return
        try:entry=workflow_entry(self.identifier,name,self.blocks,'sd' if self.sd.get() else 'internal',self.codes)
        except ValueError as error:messagebox.showerror(self.title(),str(error),parent=self);return
        if self.on_save(entry) is not False:self.destroy()
