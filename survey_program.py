import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
import json
import pandas as pd
from datetime import datetime
import math

######################################
# 데이터베이스 관련 함수
######################################
def init_db():
    """응답 저장을 위한 데이터베이스와 테이블을 초기화합니다."""
    conn = sqlite3.connect("survey.db")
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS responses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            survey_name TEXT,
            response TEXT,
            submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

def insert_response(survey_name, response_dict):
    """설문 응답을 데이터베이스에 저장합니다."""
    conn = sqlite3.connect("survey.db")
    cur = conn.cursor()
    response_json = json.dumps(response_dict, ensure_ascii=False)
    cur.execute("INSERT INTO responses (survey_name, response) VALUES (?, ?)",
                (survey_name, response_json))
    conn.commit()
    conn.close()

######################################
# 개별 설문 응답 평탄화 후 엑셀 내보내기 함수
######################################
def export_flattened_responses_for_survey(survey_name):
    """
    지정된 설문(survey_name)에 대해 DB의 응답을 평탄화하여
    첫 번째 열: 순서, 두 번째 열: 문항, 세 번째 열: 답변 형식의 엑셀 파일로 저장합니다.
    """
    conn = sqlite3.connect("survey.db")
    cur = conn.cursor()
    cur.execute("SELECT * FROM responses WHERE survey_name = ? ORDER BY submitted_at", (survey_name,))
    rows = cur.fetchall()
    conn.close()

    export_data = []
    seq = 1
    for row in rows:
        try:
            response_dict = json.loads(row[2])
        except Exception as e:
            continue
        for question, answer in response_dict.items():
            if isinstance(answer, list):
                answer_str = ", ".join(answer)
            else:
                answer_str = answer
            export_data.append([seq, question, answer_str])
            seq += 1
    if not export_data:
        messagebox.showinfo("알림", f"{survey_name} 설문에 대한 응답 데이터가 없습니다.")
        return
    df = pd.DataFrame(export_data, columns=["순서", "문항", "답변"])
    filename = f"{survey_name}_responses_flat_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    try:
        df.to_excel(filename, index=False)
        messagebox.showinfo("엑셀 내보내기 완료", f"엑셀 파일로 저장되었습니다:\n{filename}")
    except Exception as e:
        messagebox.showerror("Error", str(e))

######################################
# 설문 작성 모드 (Survey Designer)
######################################
class SurveyDesigner:
    def __init__(self, parent):
        self.parent = parent
        # 설문 정보를 저장 (설문 이름과 질문 리스트)
        self.survey = {"name": "", "questions": []}
        # 현재 작성 중인 문항(질문과 옵션 목록)
        self.current_question = {"question": "", "options": []}
        self.build_gui()
        
    def build_gui(self):
        # 설문 이름 입력
        lbl_name = tk.Label(self.parent, text="설문 이름:")
        lbl_name.grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.entry_name = tk.Entry(self.parent, width=40)
        self.entry_name.grid(row=0, column=1, padx=5, pady=5, sticky="w")
        
        # 설문 문항 입력
        lbl_question = tk.Label(self.parent, text="설문 문항:")
        lbl_question.grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.entry_question = tk.Entry(self.parent, width=50)
        self.entry_question.grid(row=1, column=1, padx=5, pady=5, sticky="w")
        
        # 문항 유형 선택 (객관식/주관식)
        lbl_type = tk.Label(self.parent, text="문항 유형:")
        lbl_type.grid(row=2, column=0, padx=5, pady=5, sticky="w")
        self.question_type_var = tk.StringVar(value="객관식")
        self.combobox_type = ttk.Combobox(self.parent, textvariable=self.question_type_var, 
                                          values=["객관식", "주관식"], state="readonly", width=10)
        self.combobox_type.grid(row=2, column=1, padx=5, pady=5, sticky="w")
        self.combobox_type.bind("<<ComboboxSelected>>", self.on_type_change)
        
        # 옵션 입력 (객관식일 때만 활성화)
        lbl_option = tk.Label(self.parent, text="옵션:")
        lbl_option.grid(row=3, column=0, padx=5, pady=5, sticky="w")
        self.entry_option = tk.Entry(self.parent, width=40)
        self.entry_option.grid(row=3, column=1, padx=5, pady=5, sticky="w")
        self.btn_add_option = tk.Button(self.parent, text="옵션 추가", command=self.add_option)
        self.btn_add_option.grid(row=3, column=2, padx=5, pady=5)
        
        # 현재 문항의 옵션 목록 표시
        self.listbox_options = tk.Listbox(self.parent, height=5, width=40)
        self.listbox_options.grid(row=4, column=1, padx=5, pady=5, sticky="w")
        
        # 문항 추가 버튼
        btn_add_question = tk.Button(self.parent, text="문항 추가", command=self.add_question)
        btn_add_question.grid(row=4, column=2, padx=5, pady=5)
        
        # 작성된 문항 리스트 표시
        lbl_questions = tk.Label(self.parent, text="작성된 문항:")
        lbl_questions.grid(row=5, column=0, padx=5, pady=5, sticky="w")
        self.listbox_questions = tk.Listbox(self.parent, height=10, width=70)
        self.listbox_questions.grid(row=5, column=1, columnspan=2, padx=5, pady=5)
        
        # 설문 저장 및 불러오기 버튼
        btn_save = tk.Button(self.parent, text="설문 저장", command=self.save_survey)
        btn_save.grid(row=6, column=0, padx=5, pady=5)
        btn_load = tk.Button(self.parent, text="설문 불러오기", command=self.load_survey)
        btn_load.grid(row=6, column=1, padx=5, pady=5)
        
        # 작성된 문항 삭제 버튼 (선택한 문항 삭제)
        btn_delete = tk.Button(self.parent, text="문항 삭제", command=self.delete_question)
        btn_delete.grid(row=6, column=2, padx=5, pady=5)
        
        self.on_type_change()
        
    def on_type_change(self, event=None):
        """문항 유형에 따라 옵션 입력란을 활성/비활성화"""
        if self.question_type_var.get() == "주관식":
            self.entry_option.config(state="disabled")
            self.btn_add_option.config(state="disabled")
            self.listbox_options.delete(0, tk.END)
            self.listbox_options.config(state="disabled")
        else:
            self.entry_option.config(state="normal")
            self.btn_add_option.config(state="normal")
            self.listbox_options.config(state="normal")
            
    def add_option(self):
        """옵션 입력란의 텍스트를 현재 문항에 추가"""
        option = self.entry_option.get().strip()
        if option:
            self.current_question["options"].append(option)
            self.listbox_options.insert(tk.END, option)
            self.entry_option.delete(0, tk.END)
        else:
            messagebox.showwarning("경고", "옵션을 입력하세요.")
            
    def add_question(self):
        """문항(질문, 유형, 옵션)을 설문에 추가"""
        question_text = self.entry_question.get().strip()
        q_type = self.question_type_var.get()
        if not question_text:
            messagebox.showwarning("경고", "설문 문항을 입력하세요.")
            return
        if q_type == "객관식" and not self.current_question["options"]:
            messagebox.showwarning("경고", "객관식 문항은 최소 하나 이상의 옵션이 필요합니다.")
            return
        if q_type == "주관식":
            self.current_question["options"] = []
            
        new_q = {
            "question": question_text,
            "type": q_type,
            "options": self.current_question["options"]
        }
        self.survey["questions"].append(new_q)
        
        if q_type == "객관식":
            display_text = f"{question_text} ({q_type}) / 옵션: {', '.join(self.current_question['options'])}"
        else:
            display_text = f"{question_text} ({q_type})"
        self.listbox_questions.insert(tk.END, display_text)
        
        self.entry_question.delete(0, tk.END)
        self.listbox_options.delete(0, tk.END)
        self.current_question = {"question": "", "options": []}
        self.question_type_var.set("객관식")
        self.on_type_change()
        
    def delete_question(self):
        """리스트박스에서 선택한 문항을 삭제"""
        selected = self.listbox_questions.curselection()
        if not selected:
            messagebox.showwarning("경고", "삭제할 문항을 선택하세요.")
            return
        index = selected[0]
        # 내부 리스트와 리스트박스에서 삭제
        del self.survey["questions"][index]
        self.listbox_questions.delete(index)
        messagebox.showinfo("삭제 완료", "문항이 삭제되었습니다.")
        
    def save_survey(self):
        """설문을 JSON 파일로 저장"""
        survey_name = self.entry_name.get().strip()
        if not survey_name:
            messagebox.showwarning("경고", "설문 이름을 입력하세요.")
            return
        self.survey["name"] = survey_name
        filepath = filedialog.asksaveasfilename(defaultextension=".json",
                                                filetypes=[("JSON 파일", "*.json")],
                                                title="설문 저장")
        if filepath:
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(self.survey, f, ensure_ascii=False, indent=2)
            messagebox.showinfo("저장 완료", f"설문이 저장되었습니다:\n{filepath}")
            
    def load_survey(self):
        """JSON 파일에서 설문을 불러와 화면에 표시"""
        filepath = filedialog.askopenfilename(filetypes=[("JSON 파일", "*.json")],
                                              title="설문 불러오기")
        if filepath:
            with open(filepath, "r", encoding="utf-8") as f:
                self.survey = json.load(f)
            self.entry_name.delete(0, tk.END)
            self.entry_name.insert(0, self.survey.get("name", ""))
            self.listbox_questions.delete(0, tk.END)
            for q in self.survey.get("questions", []):
                if q.get("type", "객관식") == "객관식":
                    display_text = f"{q['question']} (객관식) / 옵션: {', '.join(q['options'])}"
                else:
                    display_text = f"{q['question']} (주관식)"
                self.listbox_questions.insert(tk.END, display_text)
            messagebox.showinfo("불러오기 완료", "설문을 불러왔습니다.")

######################################
# 설문 응답 모드 (Survey Responder) - 페이지네이션 기능 포함
######################################
class SurveyResponder:
    def __init__(self, parent):
        self.parent = parent
        self.survey = {}              # JSON 파일에서 불러온 전체 설문 정보
        self.survey_questions = []    # 전체 문항 리스트
        self.response_vars = {}       # 각 문항별 응답 변수 (문항 텍스트를 key로 사용)
        self.current_page = 0         # 현재 페이지 (0부터 시작)
        self.questions_per_page = 10   # 한 페이지당 표시할 문항 수 (필요에 따라 조정)
        self.build_gui()
        
    def build_gui(self):
        # 상단: 설문 불러오기 버튼
        btn_load = tk.Button(self.parent, text="설문 불러오기", command=self.load_survey)
        btn_load.pack(anchor="w", padx=5, pady=5)
        
        # 문항을 표시할 프레임 (페이지별로 내용 채워짐)
        self.survey_frame = tk.Frame(self.parent)
        self.survey_frame.pack(fill="both", expand=True, padx=5, pady=5)
        
        # 페이지 네비게이션 프레임 (이전/다음 버튼 및 페이지 정보)
        self.pagination_frame = tk.Frame(self.parent)
        self.pagination_frame.pack(fill="x", padx=5, pady=5)
        
        # 하단: 응답 제출 버튼
        btn_submit = tk.Button(self.parent, text="응답 제출", command=self.submit_response)
        btn_submit.pack(anchor="w", padx=5, pady=5)
        
    def load_survey(self):
        """설문 JSON 파일을 불러와 전체 문항 정보를 저장한 후 첫 페이지부터 표시"""
        filepath = filedialog.askopenfilename(filetypes=[("JSON 파일", "*.json")],
                                              title="설문 불러오기")
        if filepath:
            with open(filepath, "r", encoding="utf-8") as f:
                self.survey = json.load(f)
            self.survey_questions = self.survey.get("questions", [])
            self.current_page = 0
            self.response_vars = {}  # 기존 응답 변수 초기화 (페이지 이동 후에도 값 누적)
            self.show_page()
            
    def show_page(self):
        """현재 페이지에 해당하는 문항만 동적으로 생성하여 표시"""
        # 기존 위젯 삭제
        for widget in self.survey_frame.winfo_children():
            widget.destroy()
            
        start_idx = self.current_page * self.questions_per_page
        end_idx = start_idx + self.questions_per_page
        page_questions = self.survey_questions[start_idx:end_idx]
        
        row = 0
        for question in page_questions:
            q_text = question["question"]
            q_type = question.get("type", "객관식")
            lbl = tk.Label(self.survey_frame, text=q_text)
            lbl.grid(row=row, column=0, sticky="w", padx=5, pady=2)
            row += 1
            
            if q_type == "객관식":
                # 객관식: 해당 문항의 응답 변수(dict)를 사용하거나 새로 생성
                if q_text not in self.response_vars:
                    self.response_vars[q_text] = {}
                for option in question["options"]:
                    if option == "기타":
                        # '기타'는 체크박스와 인접한 Entry 위젯 생성
                        if option not in self.response_vars[q_text]:
                            var = tk.BooleanVar()
                            extra_var = tk.StringVar()
                            self.response_vars[q_text][option] = {"var": var, "entry": extra_var}
                        else:
                            var = self.response_vars[q_text][option]["var"]
                            extra_var = self.response_vars[q_text][option]["entry"]
                        chk = tk.Checkbutton(self.survey_frame, text=option, variable=var)
                        chk.grid(row=row, column=0, sticky="w", padx=20, pady=2)
                        entry = tk.Entry(self.survey_frame, textvariable=extra_var, state="disabled", width=40)
                        entry.grid(row=row, column=1, sticky="w", padx=5, pady=2)
                        var.trace_add("write", lambda *args, v=var, e=entry: e.config(state="normal") if v.get() else e.config(state="disabled"))
                        row += 1
                    else:
                        if option not in self.response_vars[q_text]:
                            var = tk.BooleanVar()
                            self.response_vars[q_text][option] = var
                        else:
                            var = self.response_vars[q_text][option]
                        chk = tk.Checkbutton(self.survey_frame, text=option, variable=var)
                        chk.grid(row=row, column=0, sticky="w", padx=20, pady=2)
                        row += 1
            else:
                # 주관식 문항: StringVar 기반 Entry 생성
                if q_text not in self.response_vars:
                    var = tk.StringVar()
                    self.response_vars[q_text] = var
                else:
                    var = self.response_vars[q_text]
                entry = tk.Entry(self.survey_frame, textvariable=var, width=50)
                entry.grid(row=row, column=0, sticky="w", padx=20, pady=2)
                row += 1
                
        self.update_pagination_controls()
        
    def update_pagination_controls(self):
        """이전/다음 버튼과 페이지 정보를 갱신하여 배치"""
        for widget in self.pagination_frame.winfo_children():
            widget.destroy()
        total_pages = math.ceil(len(self.survey_questions) / self.questions_per_page)
        
        btn_prev = tk.Button(self.pagination_frame, text="이전 페이지", command=self.show_previous_page)
        btn_prev.pack(side="left", padx=5)
        if self.current_page == 0:
            btn_prev.config(state="disabled")
            
        page_info = tk.Label(self.pagination_frame, text=f"페이지 {self.current_page+1} / {total_pages}")
        page_info.pack(side="left", padx=5)
        
        btn_next = tk.Button(self.pagination_frame, text="다음 페이지", command=self.show_next_page)
        btn_next.pack(side="left", padx=5)
        if self.current_page >= total_pages - 1:
            btn_next.config(state="disabled")
            
    def show_previous_page(self):
        """이전 페이지로 이동"""
        if self.current_page > 0:
            self.current_page -= 1
            self.show_page()
            
    def show_next_page(self):
        """다음 페이지로 이동"""
        total_pages = math.ceil(len(self.survey_questions) / self.questions_per_page)
        if self.current_page < total_pages - 1:
            self.current_page += 1
            self.show_page()
            
    def submit_response(self):
        """모든 문항에 대해 입력된 응답값을 수집하여 DB에 저장"""
        if not self.survey:
            messagebox.showwarning("경고", "설문이 로드되지 않았습니다.")
            return
        response_dict = {}
        for q_text, widget in self.response_vars.items():
            if isinstance(widget, dict):
                selected_options = []
                for option, var_data in widget.items():
                    if isinstance(var_data, dict):
                        if var_data["var"].get():
                            extra_text = var_data["entry"].get().strip()
                            if extra_text:
                                selected_options.append(f"기타: {extra_text}")
                            else:
                                selected_options.append("기타")
                    else:
                        if var_data.get():
                            selected_options.append(option)
                response_dict[q_text] = selected_options
            else:
                response_dict[q_text] = widget.get().strip()
        survey_name = self.survey.get("name", "UnnamedSurvey")
        insert_response(survey_name, response_dict)
        messagebox.showinfo("응답 저장", "응답이 저장되었습니다.")
        
######################################
# 응답 관리 모드 (Response Manager)
######################################
class ResponseManager:
    def __init__(self, parent):
        self.parent = parent
        self.build_gui()
        
    def build_gui(self):
        top_frame = tk.Frame(self.parent)
        top_frame.pack(fill="x", padx=5, pady=5)
        
        btn_refresh = tk.Button(top_frame, text="새로고침", command=self.load_surveys)
        btn_refresh.pack(side="left", padx=5)
        
        btn_export = tk.Button(top_frame, text="선택 설문 엑셀 내보내기", command=self.export_selected_survey)
        btn_export.pack(side="left", padx=5)
        
        btn_delete = tk.Button(top_frame, text="선택 설문 삭제", command=self.delete_selected_survey)
        btn_delete.pack(side="left", padx=5)
        
        self.tree = ttk.Treeview(self.parent, columns=("설문 이름", "응답 개수", "마지막 제출일"), show="headings")
        self.tree.heading("설문 이름", text="설문 이름")
        self.tree.heading("응답 개수", text="응답 개수")
        self.tree.heading("마지막 제출일", text="마지막 제출일")
        self.tree.pack(fill="both", expand=True, padx=5, pady=5)
        
        self.tree.bind("<Double-1>", self.on_double_click)
        self.load_surveys()
        
    def load_surveys(self):
        """DB에 저장된 응답을 설문별로 그룹화하여 Treeview에 표시"""
        for row in self.tree.get_children():
            self.tree.delete(row)
        conn = sqlite3.connect("survey.db")
        cur = conn.cursor()
        cur.execute("""
            SELECT survey_name, COUNT(*), MAX(submitted_at)
            FROM responses
            GROUP BY survey_name
            ORDER BY MAX(submitted_at) DESC
        """)
        rows = cur.fetchall()
        conn.close()
        self.survey_list = {}
        for r in rows:
            survey_name, count, last_submit = r
            self.tree.insert("", tk.END, iid=survey_name, values=(survey_name, count, last_submit))
            self.survey_list[survey_name] = r
            
    def export_selected_survey(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("경고", "엑셀로 내보낼 설문을 선택하세요.")
            return
        survey_name = selected[0]
        export_flattened_responses_for_survey(survey_name)
        
    def delete_selected_survey(self):
        """선택한 설문에 해당하는 모든 응답 데이터를 DB에서 삭제"""
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("경고", "삭제할 설문을 선택하세요.")
            return
        survey_name = selected[0]
        confirm = messagebox.askyesno("삭제 확인", f"{survey_name} 설문에 저장된 모든 응답을 삭제하시겠습니까?")
        if confirm:
            conn = sqlite3.connect("survey.db")
            cur = conn.cursor()
            cur.execute("DELETE FROM responses WHERE survey_name = ?", (survey_name,))
            conn.commit()
            conn.close()
            messagebox.showinfo("삭제 완료", f"{survey_name} 설문 응답이 삭제되었습니다.")
            self.load_surveys()
        
    def on_double_click(self, event):
        """더블클릭 시 선택한 설문의 응답 세부 정보를 팝업으로 표시"""
        selected = self.tree.selection()
        if not selected:
            return
        survey_name = selected[0]
        conn = sqlite3.connect("survey.db")
        cur = conn.cursor()
        cur.execute("SELECT response FROM responses WHERE survey_name = ?", (survey_name,))
        rows = cur.fetchall()
        conn.close()
        details = ""
        for i, row in enumerate(rows, start=1):
            try:
                response_dict = json.loads(row[0])
                details += f"{i}번째 응답:\n{json.dumps(response_dict, ensure_ascii=False, indent=2)}\n\n"
            except:
                details += f"{i}번째 응답: {row[0]}\n\n"
        if details:
            messagebox.showinfo("응답 세부 정보", details)
        else:
            messagebox.showinfo("응답 세부 정보", "해당 설문에 저장된 응답이 없습니다.")

######################################
# 메인 함수: 전체 창 및 탭 구성
######################################
def main():
    init_db()
    root = tk.Tk()
    root.title("설문 프로그램")
    
    notebook = ttk.Notebook(root)
    designer_frame = tk.Frame(notebook)
    responder_frame = tk.Frame(notebook)
    manager_frame = tk.Frame(notebook)
    
    notebook.add(designer_frame, text="설문 작성")
    notebook.add(responder_frame, text="설문 응답")
    notebook.add(manager_frame, text="응답 관리")
    notebook.pack(expand=True, fill="both")
    
    SurveyDesigner(designer_frame)
    SurveyResponder(responder_frame)
    ResponseManager(manager_frame)
    
    root.mainloop()
    
if __name__ == "__main__":
    main()
