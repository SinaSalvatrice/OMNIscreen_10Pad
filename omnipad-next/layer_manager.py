"""Visible Layerverwaltung for OmniPad Next; edits remain local until upload."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog,colorchooser

from layer_operations import add_layer,rename_layer,delete_layer,move_layer,clear_layers
from model import validate

class LayerManager(tk.Toplevel):
    def __init__(self,editor):
        super().__init__(editor.root)
        self.editor=editor
        self.history=[]
        self.title('Layer verwalten')
        self.geometry('850x540')
        self.transient(editor.root)
        ttk.Label(self,text='Layer verwalten',font=('Segoe UI',15,'bold')).pack(anchor='w',padx=16,pady=12)
        self.table=ttk.Treeview(self,columns=('number','name','start','color'),show='headings',selectmode='extended')
        for column,title,width in (('number','Nr.',50),('name','Name',300),('start','Startlayer',100),('color','Farbe',100)):
            self.table.heading(column,text=title);self.table.column(column,width=width)
        self.table.pack(fill='both',expand=True,padx=16,pady=8)
        self.context_menu=None
        self.table.bind('<Button-3>',self.context)
        buttons=ttk.Frame(self);buttons.pack(fill='x',padx=16,pady=8)
        for caption,command in (('Neu',self.add),('Duplizieren',self.duplicate),('Umbenennen',self.rename),
                                ('Farbe',self.color),('↑',lambda:self.move(-1)),('↓',lambda:self.move(1)),
                                ('Als Startlayer',self.start),('Löschen',self.delete),('Rückgängig',self.undo)):
            ttk.Button(buttons,text=caption,command=command).pack(side='left',padx=2)
        bulk=ttk.Frame(self);bulk.pack(fill='x',padx=16,pady=4)
        ttk.Button(bulk,text='Alle auswählen',command=lambda:self.table.selection_set(self.table.get_children())).pack(side='left')
        ttk.Button(bulk,text='Ausgewählte Layer leeren',command=self.clear_selected).pack(side='left',padx=6)
        ttk.Label(bulk,text='Mehrfachauswahl: Strg oder Umschalt').pack(side='left',padx=6)
        self.info=tk.StringVar()
        ttk.Label(self,textvariable=self.info,wraplength=800).pack(fill='x',padx=16,pady=10)
        self.refresh(editor.layer)

    def context(self,event):
        row=self.table.identify_row(event.y)
        if not row:return 'break'
        if row not in self.table.selection():self.table.selection_set(row)
        self.table.focus(row)
        if self.context_menu is not None:self.context_menu.destroy()
        self.context_menu=tk.Menu(self,tearoff=False)
        self.context_menu.add_command(label='Layer leeren' if len(self.table.selection())==1 else 'Ausgewählte Layer leeren',command=self.clear_selected)
        self.context_menu.add_command(label='Rückgängig',command=self.undo,state='normal' if self.history else 'disabled')
        try:self.context_menu.tk_popup(event.x_root,event.y_root)
        finally:self.context_menu.grab_release()
        return 'break'

    def selected(self):
        selection=self.table.selection()
        return int(selection[0]) if selection else self.editor.layer

    def refresh(self,index):
        self.table.delete(*self.table.get_children())
        for i,layer in enumerate(self.editor.project['layers']):
            self.table.insert('', 'end',iid=str(i),values=(i,layer['name'],
                              'Ja' if i==self.editor.project.get('default_layer',1) else '',layer.get('accent','Werkseinstellung')))
        self.table.selection_set(str(index));self.table.focus(str(index));self.table.see(str(index))
        self.info.set(f"{len(self.editor.project['layers'])}/12 Layer. Änderungen bleiben im lokalen Entwurf. "
                      'Nach Strukturänderungen Belegung und alle LED-Profile erneut übertragen. '
                      'Neun eigene Lichtprofile am Pad; weitere Layer verwenden das Startlayer-Licht.')

    def apply(self,operation):
        if self.editor.usb_busy:
            messagebox.showinfo('Layer verwalten','Bitte die laufende Übertragung abwarten.',parent=self)
            return
        snapshot=deepcopy(self.editor.project)
        selected=self.editor.layer
        try:
            index=operation()
            validate(self.editor.project)
        except (ValueError,KeyError,IndexError) as error:
            self.editor.project=snapshot
            messagebox.showerror('Layer verwalten',str(error),parent=self)
            return
        self.history.append((snapshot,selected))
        self.history=self.history[-20:]
        self.updated(index)

    def updated(self,index):
        self.editor.layer=index
        self.editor.project['active_layer']=index
        self.editor.refresh_layer_choices()
        self.editor.events.clear()
        self.editor.mark_changed();self.editor.build_page();self.refresh(index)

    def add(self):
        name=simpledialog.askstring('Neuer Layer','Name des neuen Layers:',parent=self)
        if name is not None:self.apply(lambda:add_layer(self.editor.project,name))
    def duplicate(self):
        index=self.selected()
        name=simpledialog.askstring('Layer duplizieren','Name der Kopie:',parent=self)
        if name is not None:self.apply(lambda:add_layer(self.editor.project,name,index))
    def rename(self):
        index=self.selected()
        name=simpledialog.askstring('Layer umbenennen','Neuer Name:',initialvalue=self.editor.project['layers'][index]['name'],parent=self)
        if name is not None:self.apply(lambda:rename_layer(self.editor.project,index,name))
    def color(self):
        index=self.selected()
        color=colorchooser.askcolor(parent=self,color=self.editor.project['layers'][index].get('accent','#55A69D'))[1]
        def change():self.editor.project['layers'][index]['accent']=color;return index
        if color:self.apply(change)
    def move(self,offset):
        index=self.selected();destination=index+offset
        if 0<=destination<len(self.editor.project['layers']):
            self.apply(lambda:move_layer(self.editor.project,index,destination))
    def start(self):
        index=self.selected()
        def change():self.editor.project['default_layer']=index;return index
        self.apply(change)
    def delete(self):
        index=self.selected();name=self.editor.project['layers'][index]['name']
        if messagebox.askyesno('Layer löschen',f'„{name}“ löschen? Verweise auf diesen Layer werden deaktiviert. '
                               'Mit Rückgängig kannst du die Änderung zurücknehmen.',parent=self):
            self.apply(lambda:delete_layer(self.editor.project,index))
    def clear_selected(self):
        indices=[int(i) for i in self.table.selection()]
        if not indices:return
        names=', '.join(self.editor.project['layers'][i]['name'] for i in indices)
        if messagebox.askyesno('Layer leeren',f'Alle Tasten-, Encoder- und Reglerbelegungen in {names} leeren?\nLayernamen und Licht bleiben erhalten. Rückgängig ist möglich.',parent=self):
            self.apply(lambda:clear_layers(self.editor.project,indices))
            self.table.selection_set([str(i) for i in indices])

    def undo(self):
        if self.history:
            self.editor.project,index=self.history.pop();self.updated(index)
