import re
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[2] / "outputs"
sys.path.insert(0, str(HERE / ".docx_deps"))

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


ATTACH = Path(r"C:\Users\Elior\.codex\attachments")
source = (ATTACH / "1d515b72-12a7-423d-809d-81e2e372dd63/Pasted text.txt").read_text(encoding="utf-8-sig").splitlines()
chapter = (ATTACH / "463240c6-f278-47ea-93ba-1e9e82391775/Pasted text.txt").read_text(encoding="utf-8-sig").splitlines()
run = HERE / "nv5/method_audit_20261119"
assets = run / "bao_cao_4_5"
doc = Document()

section = doc.sections[0]
section.page_width, section.page_height = Cm(21), Cm(29.7)
section.top_margin = section.bottom_margin = Cm(2.15)
section.left_margin, section.right_margin = Cm(2.6), Cm(2.15)

for name, size in (("Normal", 13), ("Heading 1", 15), ("Heading 2", 14), ("Heading 3", 13), ("Caption", 11)):
    style = doc.styles[name]
    style.font.name = "Times New Roman"
    style.font.size = Pt(size)
    style.font.color.rgb = RGBColor.from_string("171717")
    style._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Times New Roman")
    if name.startswith("Heading"):
        style.font.bold = True
        style.paragraph_format.space_before = Pt(10)
        style.paragraph_format.space_after = Pt(5)

normal = doc.styles["Normal"].paragraph_format
normal.line_spacing = 1.25
normal.first_line_indent = Cm(.72)
normal.space_after = Pt(5)
normal.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
caption = doc.styles["Caption"].paragraph_format
caption.first_line_indent = Cm(0)
caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
caption.space_before = Pt(5)
caption.space_after = Pt(6)
caption.keep_with_next = False
table_style = doc.styles.add_style("Chữ trong bảng", WD_STYLE_TYPE.PARAGRAPH)
table_style.base_style = doc.styles["Normal"]
table_style.font.size = Pt(10.5)
fmt = table_style.paragraph_format
fmt.first_line_indent = Cm(0)
fmt.space_before = fmt.space_after = Pt(3)
fmt.line_spacing = 1.05


def table(title, headers, data, widths):
    doc.add_paragraph(title, "Caption").paragraph_format.keep_with_next = True
    grid = doc.add_table(rows=1, cols=len(headers))
    grid.style = "Table Grid"
    grid.alignment = WD_TABLE_ALIGNMENT.CENTER
    grid.autofit = False
    for col, width in zip(grid.columns, widths):
        col.width = Cm(width)
    row = grid.rows[0]
    row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for index, values in enumerate([headers, *data]):
        if index:
            row = grid.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for j, (cell, value, width) in enumerate(zip(row.cells, values, widths)):
            cell.width = Cm(width)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cell.paragraphs[0]
            p.style = table_style
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(str(value))
            if index == 0:
                r.bold = True
                shading = OxmlElement("w:shd")
                shading.set(qn("w:fill"), "E7EDF4")
                cell._tc.get_or_add_tcPr().append(shading)


def number(x, digits=4):
    if pd.isna(x):
        return "—"
    if x == 0:
        x = 0.0
    return f"{x:.{digits}f}".replace(".", ",").replace("-", "−")


def count(x):
    return f"{x:,}".replace(",", ".")


def model(s):
    return s.replace("Persistence Day t-96", "Persistence t−96").replace(
        "Persistence Week t-672", "Persistence t−672").replace("Persistence t-1", "Persistence t−1")


def report_table(n, title):
    get = lambda name, **kw: pd.read_csv(assets / name, **kw)
    if n == 1:
        lines = source[8:23]
        table(title, lines[:3], [lines[i:i+3] for i in range(3, 15, 3)], [3.5, 8.4, 4.2])
    elif n in (2, 5):
        d = get(f"Bảng 4.5.{n} - tổng hợp.csv", header=[0, 1], index_col=0)
        headers = ["Mô hình", "Occ.\nMAE", "Occ.\nRMSE", "Occ.\nR²", "Arr.\nMAE", "Arr.\nRMSE", "Arr.\nR²"]
        table(title, headers, [[model(i), *map(number, r)] for i, r in d.iterrows()], [4.1] + [2] * 6)
    elif n in (3, 4):
        d = get(f"Bảng 4.5.{n} - theo cụm.csv")
        data = [[r.cluster_id, number(r.MAE), number(r.RMSE), number(r.R2),
                 number(r.RMSE_baseline), number(r.RMSE_reduction_pct, 2)] for r in d.itertuples()]
        table(title, ["Cụm vị trí", "MAE\nXGBoost", "RMSE\nXGBoost", "R²\nXGBoost",
                      "RMSE\nđối chứng", "Giảm RMSE\n(%)"], data, [4.2, 2.15, 2.35, 2.15, 2.6, 2.65])
    elif n == 6:
        d = get("Bảng 4.5.6 - occupancy theo trạng thái.csv").set_index(["state", "model"])
        data = []
        total = sum(d.loc[(i, "XGBoost"), "n"] for i in ("Giữ nguyên", "Thay đổi"))
        for state in ("Giữ nguyên", "Thay đổi"):
            xg, base = (d.loc[(state, m)] for m in ("XGBoost", "Persistence t-1"))
            data.append([state, count(int(xg.n)), number(xg.n / total * 100, 2), number(xg.MAE),
                         number(base.MAE), number(xg.RMSE), number(base.RMSE)])
        table(title, ["Trạng thái", "Số khung", "Tỷ trọng\n(%)", "MAE\nXGBoost", "MAE\nt−1",
                      "RMSE\nXGBoost", "RMSE\nt−1"], data, [3.2, 2.1, 2.1, 2.2, 2.0, 2.3, 2.2])
    elif n == 7:
        d = pd.read_csv(run / "robustness/arrivals_summary.csv", dtype={"actual_group": str}).set_index(["actual_group", "model"])
        data = []
        for group, label in (("0", "0"), ("1", "1"), ("2+", "Từ 2"), ("all", "Toàn kỳ")):
            data.append([label, count(int(d.loc[(group, "XGBoost"), "bins"])),
                         *[number(d.loc[(group, m), "MAE"]) for m in
                           ("Always zero", "Historical Mean", "Random Forest", "XGBoost")],
                         number(d.loc[(group, "XGBoost"), "bias"])])
        table(title, ["Số phiên\nthực tế", "Số khung", "MAE\nluôn 0", "MAE\nHistorical Mean",
                      "MAE\nRandom Forest", "MAE\nXGBoost", "Sai lệch\nXGBoost"], data,
              [2.1, 2.1, 2.0, 2.8, 2.6, 2.2, 2.3])
    elif n == 8:
        d = get("Bảng 4.5.8 - gain theo nhóm.csv").set_index(["target", "group"])
        data = []
        for label in ("Lag ngắn hạn", "Lag ngày/tuần", "Trung bình trượt", "Lịch"):
            o, a = (d.loc[(t, label)] for t in ("occupancy_ports", "session_arrivals"))
            data.append([label, number(o["mean"], 2), f"{number(o['min'], 2)}–{number(o['max'], 2)}",
                         number(a["mean"], 2), f"{number(a['min'], 2)}–{number(a['max'], 2)}"])
        table(title, ["Nhóm đặc trưng", "Occ. TB\n(%)", "Occ. min–max\n(%)",
                      "Arr. TB\n(%)", "Arr. min–max\n(%)"], data, [4.1, 2.6, 3.4, 2.6, 3.4])
    elif n == 9:
        d = get("Bảng 4.5.9 - chiếm dụng cao.csv").set_index("model")
        data = [[model(m), *[number(d.loc[m, c]) for c in ("MAE", "RMSE", "bias")]]
                for m in ("Historical Mean", "Persistence t-1", "Ridge", "Random Forest", "XGBoost")]
        table(title, ["Mô hình", "MAE", "RMSE", "Sai lệch có dấu"], data, [5.6, 3.2, 3.2, 4.1])


def historical_table():
    doc.add_paragraph("d) Kiểm chứng theo thời gian", "Heading 3")
    doc.add_paragraph(
        "Hai cửa sổ lịch sử dùng lại giao thức dự báo một bước. Với test nửa cuối năm 2018, mô hình "
        "được huấn luyện đến hết năm 2017 và chọn cấu hình trên nửa đầu năm 2018. Với test nửa đầu năm "
        "2019, mô hình được huấn luyện đến hết nửa đầu năm 2018 và chọn cấu hình trên nửa cuối năm 2018. "
        "Các mốc dùng UTC. Kỳ nửa đầu năm 2019 trùng với validation của thiết kế chính và phục vụ kiểm chứng hồi cứu."
    )
    d = pd.read_csv(run / "robustness/occupancy_summary.csv").set_index(["window", "model"])
    main = pd.read_csv(run / "summary_nonconstant_clusters.csv")
    main = main.loc[main.target.eq("occupancy_ports") & main["split"].eq("test")].set_index("model")
    records = []
    for window, text in (("2018_H2", "Nửa cuối 2018"), ("2019_H1", "Nửa đầu 2019"), ("main", "Nửa cuối 2019 (chính)")):
        frame = main if window == "main" else d.loc[window]
        base, xg = (frame.loc[m] for m in ("Persistence t-1", "XGBoost"))
        gain = 100 * (1 - xg.RMSE / base.RMSE)
        records.append([text, number(base.MAE), number(xg.MAE), number(base.RMSE), number(xg.RMSE),
                        ("Giảm " if gain >= 0 else "Tăng ") + number(abs(gain), 2) + "%"])
    table("Bảng 4.5.10. Sai số dự báo occupancy theo các kỳ kiểm thử",
          ["Kỳ kiểm thử", "MAE\nt−1", "MAE\nXGBoost", "RMSE\nt−1", "RMSE\nXGBoost", "Thay đổi RMSE\ncủa XGBoost"],
          records, [4.0, 2.0, 2.2, 2.1, 2.2, 3.6])
    doc.add_paragraph(
        "Chỉ số được tính riêng theo cụm rồi lấy trung bình đều trên tám cụm có chuỗi biến động ở mỗi kỳ. "
        "Trong nửa cuối năm 2018, XGBoost giảm RMSE tại sáu cụm nhưng tăng mạnh tại CAMBRIDGE và TED THOMPSON, "
        "làm RMSE trung bình tăng 30,16%. Trong nửa đầu năm 2019, XGBoost giảm RMSE ở cả tám cụm. "
        "Persistence t−1 có MAE trung bình thấp hơn trong cả ba kỳ."
    )


updates = {
    96: "Đối với occupancy, XGBoost đạt RMSE 0,4652 và R² 0,9131, tốt nhất trong bảy mô hình ở mức tổng hợp. "
        "RMSE giảm 4,72% so với persistence t−1. Persistence t−1 đạt MAE thấp nhất là 0,2148, trong khi XGBoost đạt "
        "0,2705. Việc lựa chọn mô hình phụ thuộc vào mức ưu tiên giữa MAE và RMSE.",
    97: source[96].replace("0,4703 và 0,4710", "0,4695 và 0,4713"),
    98: "Đối với arrivals, Random Forest đạt RMSE thấp nhất là 0,3621, sát với XGBoost ở mức 0,3623. "
        "Historical Mean đạt MAE thấp nhất trong bảy mô hình chính là 0,1936, còn XGBoost đạt 0,2129. "
        "R² trung bình của XGBoost là 0,2168. Các mô hình persistence đều có R² trung bình âm cho arrivals.",
    99: source[98].replace("0,3041/0,5231/0,9022", "0,3043/0,5234/0,9022").replace("0,2409/0,4078/0,1186", "0,2395/0,4076/0,1189"),
    238: "Đối với occupancy, XGBoost có RMSE thấp nhất ở bảy trong tám cụm có hoạt động. Tại RINCONADA LIB, "
         "Random Forest đạt RMSE thấp hơn XGBoost. Khi đối chiếu riêng với persistence t−1, XGBoost giảm RMSE ở cả "
         "tám cụm, từ 2,86% tại RINCONADA LIB đến 6,33% tại HAMILTON. Persistence t−1 có MAE thấp nhất tại cả tám cụm.",
    239: source[238].replace("0,7039", "0,7014").replace("0,9261 và 0,8547", "0,9266 và 0,8547"),
    240: "Đối với arrivals, XGBoost có RMSE thấp nhất ở sáu trong tám cụm có hoạt động. Random Forest có RMSE "
         "thấp nhất tại CAMBRIDGE và WEBSTER. So với Historical Mean, XGBoost giảm RMSE từ 0,50% tại RINCONADA LIB "
         "đến 10,78% tại CAMBRIDGE. R² của XGBoost trên tám cụm nằm trong khoảng 0,0486–0,1719.",
    306: "Các mô hình giữ tham số huấn luyện từ train. Quan sát quá khứ được cập nhật theo thiết lập dự báo một bước.",
    307: "Trong năm 2020, persistence t−1 có MAE occupancy thấp nhất, đạt 0,0996. XGBoost có RMSE tốt nhất "
         "ở mức 0,322145, rất gần 0,322563 của t−1. Với arrivals, Ridge đạt RMSE thấp nhất là 0,2419, "
         "còn persistence t−672 đạt MAE thấp nhất là 0,1004.",
    308: source[307].replace("0,0316", "0,0503"),
    339: source[338].replace("0,1147", "0,1156").replace("1,0171", "1,0139").replace("1,0962", "1,0946"),
    340: "Trong 141.312 khung arrivals, 120.877 khung không có phiên (85,54%), 17.178 khung có đúng một phiên "
         "(12,16%) và 3.257 khung có ít nhất hai phiên (2,30%). Bảng 4.5.7 so sánh các mô hình trên cùng khung, "
         "với sai lệch có dấu bằng dự báo trừ quan sát.",
    371: "Đối chứng luôn 0 đạt MAE thấp nhất toàn kỳ (0,1716), do đa số khung không có phiên. Khi có từ hai "
         "phiên trở lên, MAE giảm từ 2,1217 với đối chứng luôn 0 xuống 1,7646 với Random Forest và 1,7955 với "
         "XGBoost. Sai lệch có dấu của XGBoost trong nhóm này là −1,7955 phiên mỗi khung. RMSE toàn kỳ tương ứng "
         "là 0,4698 với đối chứng luôn 0, 0,4073 với Random Forest và 0,4076 với XGBoost. Chỉ số được lấy trung bình "
         "đều trên tám cụm có hoạt động.",
    417: "Lag ngắn hạn chiếm 78,96% gain trung bình, dao động 72,99–87,13% giữa các cụm. Riêng lag một khung "
         "chiếm 66,28% và trung bình trượt chiếm 19,22%. Trong nhóm trung bình trượt, cửa sổ 4 khung có tỷ trọng lớn "
         "nhất, đạt 18,97% trên tổng gain.",
    420: "Đối với arrivals, đặc trưng lịch chiếm 43,60%, trung bình trượt 42,58%, lag ngày/tuần 11,60% và lag ngắn "
         "hạn 2,22%. Đặc trưng riêng lẻ có tỷ trọng lớn nhất là trung bình trượt 12 khung (29,79%), tiếp theo là hour_cos (15,31%).",
    421: source[420].replace("30,37% đến 63,97%", "26,59% đến 69,49%").replace("19,21% đến 57,81%", "18,14% đến 61,14%"),
    469: source[468].replace("0,7062", "0,7072").replace("0,5132", "0,5153").replace("0,3041", "0,3043").replace("0,5231", "0,5234").replace("−0,2707", "−0,2728"),
    472: "Đối với occupancy, XGBoost giảm RMSE so với persistence t−1 trong hai kỳ năm 2019. Trong nửa cuối "
         "năm 2018, RMSE của XGBoost cao hơn 30,16% ở mức tổng hợp. Persistence t−1 đạt MAE thấp hơn ở cả ba kỳ. "
         "Kết quả cho thấy lựa chọn mô hình phụ thuộc vào giai đoạn, cụm và thước đo ưu tiên.",
    473: "Đối với arrivals, Random Forest và XGBoost có RMSE gần nhau trong kỳ chính. Các mô hình cây giảm sai "
         "số ở những khung có phiên so với đối chứng luôn 0, nhưng vẫn dự báo thấp các đợt đến cao. Việc chuyển "
         "thành cảnh báo cần một quy tắc và thiết kế đánh giá riêng.",
}

table_last = {8: 24, 31: 94, 102: 169, 170: 237, 242: 305, 311: 338, 341: 370, 377: 412, 442: 467}
figures = sorted(assets.glob("Hình *.png"))
assert len(figures) == 4
skip_until = 0
for i, original in enumerate(source, 1):
    if i <= skip_until or not original.strip():
        continue
    text = updates.get(i, original)
    if i in table_last:
        n = int(text.split()[1].split(".")[-2])
        report_table(n, text)
        if n == 3:
            doc.add_paragraph("Đối chứng là persistence t−1. Dấu gạch ở SHERMAN biểu thị RMSE đối chứng bằng 0.")
        if n == 4:
            doc.add_paragraph("Đối chứng là Historical Mean. Dấu gạch ở SHERMAN biểu thị RMSE đối chứng bằng 0.")
        skip_until = table_last[i]
    elif text.startswith("Hình 4.5."):
        index = int(text.split()[1].split(".")[-2]) - 1
        doc.add_picture(str(figures[index]), width=Cm(15.45))
        p = doc.paragraphs[-1]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.keep_with_next = True
        doc.add_paragraph(text, "Caption")
    elif i == 471:
        historical_table()
        doc.add_paragraph("e) Tổng hợp kết quả và phạm vi áp dụng", "Heading 3")
    elif i == 1:
        doc.add_paragraph(text, "Heading 1")
    elif re.match(r"4\.5\.\d\.", text):
        doc.add_paragraph(text, "Heading 2")
    elif re.match(r"[a-z]\)", text):
        doc.add_paragraph(text, "Heading 3")
    else:
        doc.add_paragraph(text)

summary = (
    "NV5 sử dụng 259.344 phiên để xây dựng chuỗi 15 phút. Trong kỳ kiểm thử nửa cuối năm 2019, XGBoost dự báo "
    "số cổng có phiên kết nối với RMSE 0,4652 cổng và R² 0,9131 khi lấy trung bình trên chín cụm. So với "
    "đối chứng t−1, XGBoost giảm RMSE 4,72% trong kỳ này và 5,11% trong nửa đầu năm 2019, nhưng RMSE tăng "
    "30,16% trong nửa cuối năm 2018. Đối chứng t−1 có MAE trung bình thấp hơn ở cả ba kỳ. Trong stress 2020, "
    "RMSE occupancy của XGBoost và t−1 lần lượt là 0,322145 và 0,322563. Với số phiên bắt đầu, Random Forest "
    "và XGBoost có RMSE lần lượt là 0,3621 và 0,3623 phiên mỗi khung trong kỳ chính. Dự báo luôn 0 có MAE "
    "thấp nhất trong phân tích bổ sung. Cả hai mô hình cây giảm sai số ở các khung có phiên nhưng vẫn dự báo "
    "thấp các đợt đến cao."
)
for i, original in enumerate(chapter, 1):
    if not original.strip():
        continue
    if i == 1:
        p = doc.add_paragraph(original, "Heading 1")
        p.paragraph_format.page_break_before = True
    elif re.match(r"5\.\d\.\d\.", original):
        doc.add_paragraph(original, "Heading 3")
    elif re.match(r"5\.\d\.", original):
        doc.add_paragraph(original, "Heading 2")
    elif i == 21:
        doc.add_paragraph(original.replace("−0,2707", "−0,2728"))
    elif i == 27:
        doc.add_paragraph(summary)
    elif i == 32:
        text = original.replace("0,2165", "0,2168").replace("0,1186", "0,1189")
        text = text.replace("Các nghiên cứu tiếp theo", "Hai kỳ kiểm chứng lịch sử cho thấy lợi thế RMSE của "
                            "XGBoost thay đổi theo giai đoạn và cụm. Các nghiên cứu tiếp theo")
        doc.add_paragraph(text)
    else:
        doc.add_paragraph(original)

doc.core_properties.title = "Mục 4.5 và Chương 5 – Báo cáo IS403"
doc.core_properties.subject = "Cập nhật thực nghiệm NV5"
out = HERE / "Muc_4.5_va_Chuong_5_IS403_da_sua.docx"
assert len(doc.tables) == 10 and len(doc.inline_shapes) == 4
doc.save(out)
print(out)
