"""Tk desktop front door for the loop controller."""
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText
from uuid import uuid4
from contextlib import closing

from . import desk, team


def open_path(path):
    if not path.exists():
        messagebox.showinfo('AI Loop', 'No output here yet.')
    elif os.name == 'nt':
        os.startfile(path)
    else:
        subprocess.Popen(['open' if sys.platform=='darwin' else 'xdg-open', str(path)])


def field(parent, label, default='', width=13):
    ttk.Label(parent, text=label).pack(side='left', padx=(6,3))
    entry = ttk.Entry(parent, width=width)
    entry.insert(0, default)
    entry.pack(side='left', fill='x', expand=True)
    return entry


def bar(parent):
    row = ttk.Frame(parent)
    row.pack(fill='x', pady=4)
    return row


def button(row, label, command):
    b = ttk.Button(row, text=label, command=command)
    b.pack(side='left', padx=3)
    return b


def table(parent, columns):
    frame = ttk.Frame(parent)
    frame.pack(fill='both', expand=True)
    grid = ttk.Treeview(frame, columns=list(columns), show='headings', selectmode='browse')
    for name, width in columns.items():
        grid.heading(name, text=name)
        grid.column(name, width=width, minwidth=35)
    scroll = ttk.Scrollbar(frame, command=grid.yview)
    grid.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right', fill='y')
    grid.pack(fill='both', expand=True)
    return grid


class App:
    def __init__(self, root):
        self.root = root
        self.process = None
        self.messages = queue.Queue()
        root.title('AI Loop  •  Research and publishing')
        root.geometry('1040x760')
        root.minsize(825,640)
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.status = tk.StringVar(value='Ready  •  Type a request and press Run')
        heading = bar(root)
        ttk.Label(heading, text='  AI Loop', font=('TkDefaultFont',17,'bold')).pack(side='left')
        ttk.Label(heading, textvariable=self.status).pack(side='left', padx=20)
        button(heading,'Refresh',self.refresh)
        button(heading,'Stop',self.stop)
        settings = bar(root)
        self.local = tk.BooleanVar()
        self.online = tk.BooleanVar()
        ttk.Checkbutton(settings,text='Local only',variable=self.local).pack(side='left')
        ttk.Checkbutton(settings,text='Crossref',variable=self.online).pack(side='left')
        self.steps = field(settings,'Steps/job','10',4)
        self.cap = field(settings,'Calls total','24',4)
        self.budget = field(settings,'Budget $','0',6)
        self.rate = field(settings,'Max $/1M tokens','0',6)
        self.book = ttk.Notebook(root)
        self.book.pack(fill='both',expand=True,padx=10,pady=6)
        start, review, board, papers = [ttk.Frame(self.book,padding=8) for _ in range(4)]
        for frame,title in zip((start,review,board,papers),('New job','Review & resume','Scoreboard','Paper reviews')):
            self.book.add(frame,text=title)
        row = bar(start)
        self.loop = ttk.Combobox(row,state='readonly',width=30)
        self.loop.pack(side='left')
        self.loop.bind('<<ComboboxSelected>>',self.hint)
        button(row,'Add file',self.file)
        button(row,'Add folder',self.directory)
        button(row,'Clear sources',lambda:self.sources.delete(0,'end'))
        button(row,'Run',self.run)
        self.tip = ttk.Label(start,wraplength=780)
        self.tip.pack(anchor='w',pady=3)
        self.sources = tk.Listbox(start,height=3,exportselection=False)
        self.sources.pack(fill='x')
        row = bar(start)
        self.paper = field(row,'Paper ID')
        self.title = field(row,'Title',width=25)
        ttk.Label(row,text='  CSS preset ').pack(side='left')
        self.style = ttk.Combobox(row,values=('original','reading','compact'),state='readonly',width=10)
        self.style.current(0)
        self.style.pack(side='left')
        ttk.Label(start,text='Task or research question').pack(anchor='w')
        self.task = ScrolledText(start,height=3,wrap='word')
        self.task.pack(fill='both',expand=True)
        row = bar(start)
        for name, path in [('Prompt queue',desk.HERE/'Prompts'),('Programs',desk.PROGRAMS),
                           ('DP outbox',desk.ROOT/'DP/Outbox'),('OAI outbox',desk.ROOT/'OAI/Outbox')]:
            button(row,name,lambda p=path:open_path(p))
        self.runs = table(review,{'Run':170,'Status':85,'Step':80,'Calls':45,'Task':310})
        self.runs.bind('<<TreeviewSelect>>',self.describe)
        self.reason = ttk.Label(review,wraplength=780)
        self.reason.pack(anchor='w', pady=3)
        self.feedback = field(bar(review),'Feedback / redirect')
        row = bar(review)
        button(row,'Review report',lambda:self.show_run(True))
        button(row,'Working copy',lambda:self.show_run(False))
        button(row,'Preview',self.preview)
        for action in ('approve','reject','resume','more'):
            button(row,'More evidence' if action=='more' else action.title(),lambda a=action:self.run(a))
        ttk.Label(review,text='More evidence uses any sources selected in New job. Limits apply to each new launch.').pack(anchor='w')
        self.board = table(board,{'Loop':170,'Checks passed':100,'Forecast hits':100,'Replays':70,
                                  'API calls':70,'Est. $':90,'Unpriced':75})
        ttk.Label(board,text='Counts verified step outcomes. Forecast hits exclude abstentions. Costs include outstanding reservations.').pack(anchor='w')
        self.engines = table(board,{'Prediction engine':200,'Hits':100,'Hit rate':100})
        ttk.Label(board,text='Engine votes on loop steps and your approvals. Separate from the Prediction_GUI scoreboard.').pack(anchor='w')
        self.papers = table(papers,{'Time (UTC)':145,'Paper ID':100,'Call':180,'Method':165,'State':75})
        row = bar(papers)
        for label in ('WHAT CHANGES THE PAPER','Open floor','reply','metadata'):
            button(row,label,lambda n=label:self.show_paper(n))
        button(row,'Review files',lambda:open_path(team.PRIVATE/'Reviews'))
        self.log = ScrolledText(root,height=9,wrap='word',bg='#102335',fg='#e0f2f5',state='disabled')
        self.log.pack(fill='both',padx=10)
        self.prompt = ttk.Label(root, text='Budget 0 disables the dollar cap. Enter a maximum token rate to estimate cost.',wraplength=800)
        self.prompt.pack(anchor='w', padx=10)
        row = bar(root)
        self.answer = field(row,'Answer',width=45)
        self.answer.bind('<Return>',lambda _:self.send())
        self.submit = button(row,'Submit',self.send)
        self.waiting(False)
        self.refresh()
        root.after(80,self.poll)

    def hint(self,*_):
        mode = self.loops[self.loop.get()][0]
        hints = {'auto':'Type what you want done. DeepSeek plans up to three loops and passes drafts along. You confirm before anything is sent.',
                 'forecast':'Ask every connected prediction engine what comes next, from your Prediction_GUI history. Runs locally.',
                 'prediction':'Open the Prediction_GUI window. Import events and record outcomes there.',
                 'demo':'Offline example. Repair malformed JSON, recheck it and count words. Run twice to see reuse.',
                 'research':'Add evidence files or folders. Blank task runs the prompt queue. Local mode indexes only.',
                 'page':'Choose one Markdown file. Build a copy and check desktop, tablet and phone layout.',
                 'program':'Select a working folder. Review commands before granting normal system access.',
                 'binary':'Select two candidate files and enter a question. OpenRouter votes twice.'}
        self.tip.configure(text=hints.get(mode,'Use the guided inbox prompts below. Up to 30 parallel requests.'
            if mode in ('dp','oai') else 'Choose up to two locations and enter a task. Watch the log for questions.'))

    def refresh(self):
        self.loops = desk.registry()
        self.loop.configure(values=list(self.loops))
        if self.loop.get() not in self.loops:
            self.loop.set('DeepSeek auto')
        self.hint()
        selected = self.runs.selection()
        for grid in (self.runs,self.board,self.engines,self.papers):
            grid.delete(*grid.get_children())
        self.states = {}
        for root,s in desk.history():
            self.states[root.name] = s
            self.runs.insert('', 'end',iid=root.name,values=(root.name,s['status'],s['step'],s['calls'],s['task'][:120]))
        if selected and selected[0] in self.states:
            self.runs.selection_set(selected[0])
        for label,r in desk.score().items():
            self.board.insert('', 'end',values=(label,f"{r['passes']}/{r['checks']}",f"{r['correct']}/{r['predictions']}",
                r['reused'],r['calls'],f"{r['cost']:.5f}",r['unknown']))
        for name,hits,total in desk.engine_score():
            self.engines.insert('', 'end',values=(name,f'{hits}/{total}',f'{hits/total:.0%}'))
        with closing(team.database()) as db:
            for call,*info in db.execute('SELECT id,created,paper,name,method,status FROM calls ORDER BY rowid DESC LIMIT 1000'):
                self.papers.insert('', 'end',iid=call,values=info)

    def describe(self,*_):
        if self.runs.selection():
            state = self.states[self.runs.selection()[0]]
            self.reason.configure(text=state.get('reason','')[:200])

    def show_run(self,report):
        if self.runs.selection():
            name = self.runs.selection()[0]
            open_path(desk.RUNS/name/('Review.html' if report else self.states[name]['checkpoint']))

    def preview(self):
        if not self.runs.selection():
            return
        name = self.runs.selection()[0]
        state = self.states[name]
        folder = desk.RUNS/name/state['checkpoint']
        if state['mode'] != 'page' or not (folder/'current.json').is_file():
            return messagebox.showinfo('Preview','Select a page run with a completed HTML build.')
        page = (folder/desk.read(folder/'current.json')['page']).resolve()
        if folder.resolve() in page.parents and page.name.endswith('.preview.html'):
            open_path(page)

    def show_paper(self,label):
        if self.papers.selection():
            path = team.PRIVATE/'Reviews'/self.papers.selection()[0]/(label+('.json' if label=='metadata' else '.md'))
            if path.is_file():
                popup = tk.Toplevel(self.root)
                popup.title(label)
                text = ScrolledText(popup,wrap='word')
                text.pack(fill='both',expand=True)
                text.insert('end',path.read_text(encoding='utf-8') or 'Section missing in provider response.')
                text.configure(state='disabled')

    def file(self):
        for path in filedialog.askopenfilenames():
            self.sources.insert('end',path)

    def directory(self):
        path = filedialog.askdirectory()
        if path:
            self.sources.insert('end',path)

    def run(self,action=None):
        if self.process:
            return messagebox.showinfo('AI Loop','A job is already running.')
        import math
        try:
            steps, cap = int(self.steps.get()),int(self.cap.get())
            budget,rate = float(self.budget.get()),float(self.rate.get())
            if not (1<=steps<=50 and 1<=cap<=10000 and budget>=0 and rate>=0 and math.isfinite(rate+budget)):
                raise ValueError('Use 1–50 steps, 1–10000 calls and nonnegative prices.')
            if budget and not rate:
                raise ValueError('Set a maximum price per million tokens to use the budget.')
            if self.local.get() and self.online.get():
                raise ValueError('Turn off Crossref for local-only work.')
        except ValueError as error:
            return messagebox.showerror('Settings',str(error))
        self.marker = uuid4().hex
        job = dict(loop=self.loops[self.loop.get()],sources=self.sources.get(0,'end'),
                   task=self.task.get('1.0','end').strip(),style=self.style.get(),
                   online=self.online.get(),local=self.local.get(),marker=self.marker)
        if action:
            if not self.runs.selection():
                return messagebox.showinfo('Review','Select a run first.')
            name = self.runs.selection()[0]
            if action in ('approve','reject') and not messagebox.askyesno('Review',action.title()+' '+name+'?'):
                return
            job.update(action=action,folder=str(desk.RUNS/name),task=self.feedback.get().strip())
        env = dict(os.environ,PYTHONUTF8='1',LOOP_CALL_CAP=str(cap),LOOP_CALLS=str(min(cap,100)),
                   LOOP_STEPS=str(steps),LOOP_BUDGET_USD=str(budget),LOOP_USD_PER_MILLION=str(rate),
                   PAPER_ID=self.paper.get().strip(),PAPER_TITLE=self.title.get().strip())
        if action:
            # Resuming a run must not inherit unrelated paper fields from New job.
            env.update(PAPER_ID='', PAPER_TITLE='')
        self.process = subprocess.Popen([sys.executable,'-u','-m','Controller.desk'],cwd=desk.ROOT,
            env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            text=True,encoding='utf-8',errors='replace',start_new_session=os.name!='nt')
        self.process.stdin.write(json.dumps(job)+'\n')
        self.process.stdin.flush()
        self.status.set('Running  •  '+(action or self.loop.get()))
        self.prompt.configure(text='Waiting for output…')
        threading.Thread(target=self.read,args=(self.process,),daemon=True).start()

    def read(self,process):
        for line in process.stdout:
            self.messages.put(line)
        self.messages.put(process.wait())

    def waiting(self,active):
        for widget in (self.answer,self.submit):
            widget.configure(state='normal' if active else 'disabled')
        if active:
            self.answer.focus_set()

    def send(self):
        if self.process and str(self.answer['state'])!='disabled' and self.process.poll() is None:
            self.process.stdin.write(json.dumps(self.answer.get())+'\n')
            self.process.stdin.flush()
            self.answer.delete(0,'end')
            self.waiting(False)
            self.prompt.configure(text='Running…')

    def poll(self):
        for _ in range(100):
            try:
                line = self.messages.get_nowait()
            except queue.Empty:
                break
            if isinstance(line,int):
                self.process.stdin.close()
                self.process.stdout.close()
                self.process = None
                self.answer.delete(0,'end')
                self.waiting(False)
                self.status.set('Finished' if not line else 'Stopped or paused  •  Check log')
                self.prompt.configure(text='See Review & resume for controller checkpoints.')
                self.refresh()
            elif line.startswith(self.marker):
                self.prompt.configure(text=json.loads(line[len(self.marker):]))
                self.waiting(True)
            else:
                self.log.configure(state='normal')
                self.log.insert('end',line)
                self.log.see('end')
                self.log.configure(state='disabled')
        self.root.after(80,self.poll)

    def stop(self):
        if self.process and self.process.poll() is None:
            if not messagebox.askyesno('Stop job','Interrupt this job? External effects and charges may remain.'):
                return False
            if os.name=='nt':
                subprocess.run(['taskkill','/F','/T','/PID',str(self.process.pid)],check=False)
            else:
                os.killpg(self.process.pid,signal.SIGTERM)
        return True

    def close(self):
        if self.stop():
            self.root.destroy()


if __name__ == '__main__':
    window = tk.Tk()
    App(window)
    window.mainloop()
