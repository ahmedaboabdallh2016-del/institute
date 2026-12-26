
# -*- coding: utf-8 -*-
import os, sys
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.uix.popup import Popup
from kivy.metrics import dp
from kivy.core.text import LabelBase
LabelBase.register(name='Arabic', fn_regular='arabic.ttf')
LabelBase.register(name='Roboto', fn_regular='arabic.ttf')
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path: sys.path.insert(0, BASE_DIR)
try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    AR = True
except: AR = False
from database import DEFAULT_STATUSES, InstituteDB

def ar(t):
    if t is None: return ""
    s=str(t)
    if not s or not AR: return s
    try: return get_display(arabic_reshaper.reshape(s))
    except: return s

class AddDialog(BoxLayout):
    def __init__(self, app, record=None, **kwargs):
        super().__init__(orientation='vertical', spacing=dp(6), padding=dp(10), **kwargs)
        self.app=app; self.record=record; self.inputs={}
        fields=[("full_name","الاسم الكامل"),("financial_no","الرقم المالي"),("division","الشعبة"),("unit","الوحدة"),("course_name","اسم الدورة"),("batch_no","رقم الدفعة"),("location","مكان الدورة"),("score","الدرجة"),("notes","ملاحظات")]
        sc=ScrollView(); inner=GridLayout(cols=1, spacing=dp(6), size_hint_y=None); inner.bind(minimum_height=inner.setter('height'))
        for k,lbl in fields:
            inner.add_widget(Label(text=ar(lbl), size_hint_y=None, height=dp(26), font_size=17))
            ti=TextInput(multiline=False, size_hint_y=None, height=dp(44), font_size=18)
            if record:
                try: ti.text=str(record[k] if k in record.keys() else "")
                except: pass
            if k=="batch_no" and not ti.text: ti.text="1"
            if k=="location" and not ti.text: ti.text="المركز التدريبي"
            self.inputs[k]=ti; inner.add_widget(ti)
        inner.add_widget(Label(text=ar("الحالة"), size_hint_y=None, height=dp(26)))
        self.status=Spinner(text=record["status"] if record else DEFAULT_STATUSES[0], values=DEFAULT_STATUSES, size_hint_y=None, height=dp(44))
        inner.add_widget(self.status); sc.add_widget(inner); self.add_widget(sc)
        btns=BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(8))
        sv=Button(text=ar("حفظ السجل"), background_color=(0.12,0.30,0.47,1)); sv.bind(on_press=self.save)
        cn=Button(text=ar("الغاء")); cn.bind(on_press=lambda x: app.popup.dismiss())
        btns.add_widget(sv); btns.add_widget(cn); self.add_widget(btns)
    def save(self,*a):
        d={k:v.text.strip() for k,v in self.inputs.items()}
        if not d['full_name'] or not d['course_name']: return
        try: score=float(d['score']) if d['score'] else None
        except: score=None
        try: batch=int(d['batch_no'] or 1)
        except: batch=1
        self.app.db.save_enrollment_record(full_name=d['full_name'], division=d['division'], unit=d['unit'], course_name=d['course_name'], batch_no=batch, score=score, status=self.status.text, location=d['location'] or "المركز التدريبي", financial_no=d['financial_no'], notes=d['notes'], enrollment_id=self.record["enrollment_id"] if self.record else None)
        self.app.db.recalculate_standings(); self.app.popup.dismiss(); self.app.refresh()

class MainLayout(BoxLayout):
    def __init__(self,**kwargs):
        super().__init__(orientation='vertical', spacing=dp(6), padding=dp(8), **kwargs)
        self.app=App.get_running_app()
        self.add_widget(Label(font_name="arabic.ttf", text=ar("ادارة معهد"), size_hint_y=None, height=dp(44), font_size=24, bold=True))
        self.stats=Label(text="", size_hint_y=None, height=dp(28)); self.add_widget(self.stats)
        top=BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        self.search=TextInput(hint_text=ar("بحث بالاسم او الرقم..."), multiline=False); self.search.bind(text=lambda *x: self.app.refresh()); top.add_widget(self.search)
        add=Button(text=ar("+ اضافة"), size_hint_x=None, width=dp(90), background_color=(0.12,0.30,0.47,1)); add.bind(on_press=lambda x: self.app.open_add()); top.add_widget(add); self.add_widget(top)
        filt=BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        opts=self.app.db.get_filter_options()
        self.div_spinner=Spinner(text="الكل", values=["الكل"]+opts.get("divisions",[])); self.course_spinner=Spinner(text="الكل", values=["الكل"]+opts.get("courses",[])); self.status_spinner=Spinner(text="الكل", values=["الكل"]+DEFAULT_STATUSES)
        for sp in [self.div_spinner,self.course_spinner,self.status_spinner]: sp.bind(text=lambda *x: self.app.refresh()); filt.add_widget(sp)
        self.add_widget(filt)
        self.scroll=ScrollView(); self.list=GridLayout(cols=1, spacing=dp(6), size_hint_y=None); self.list.bind(minimum_height=self.list.setter('height')); self.scroll.add_widget(self.list); self.add_widget(self.scroll)

class InstituteApp(App):
    def build(self):
        self.db=InstituteDB(); self.main=MainLayout(); self.refresh(); return self.main
    def refresh(self):
        div="" if self.main.div_spinner.text=="الكل" else self.main.div_spinner.text
        cou="" if self.main.course_spinner.text=="الكل" else self.main.course_spinner.text
        sta="" if self.main.status_spinner.text=="الكل" else self.main.status_spinner.text
        st=self.db.get_summary_stats(); self.main.stats.text=ar(f"الاجمالي: {st['total']} | انهى: {st['completed']} | جاري: {st['ongoing']}")
        recs=self.db.fetch_records(search=self.main.search.text, division=div, course=cou, status=sta, limit=200)
        self.main.list.clear_widgets()
        for r in recs:
            txt=f"{r['full_name']} | {r['course_name']} | {r['score'] or ''} | {r['grade']} | {r['standing']} | {r['status']}"
            row=BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(4))
            b=Button(text=ar(txt), font_size=15); b.bind(on_press=lambda x, rec=r: self.open_add(rec))
            d=Button(text="X", size_hint_x=None, width=dp(40), background_color=(0.8,0.1,0.1,1)); d.bind(on_press=lambda x, eid=r['enrollment_id']: self.delete(eid))
            row.add_widget(b); row.add_widget(d); self.main.list.add_widget(row)
    def open_add(self, record=None):
        self.popup=Popup(title=ar("تعديل") if record else ar("اضافة"), content=AddDialog(self, record), size_hint=(0.96,0.92)); self.popup.open()
    def delete(self, eid):
        self.db.delete_enrollment(eid); self.refresh()
if __name__=='__main__': InstituteApp().run()
