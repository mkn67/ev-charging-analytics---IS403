import json
from pathlib import Path

root = Path(__file__).resolve().parents[2]
p = root / 'notebooks/05_NV5_demand_forecasting.ipynb'
n = json.loads(p.read_text(encoding='utf-8'))
def put(i, text): n['cells'][i]['source'] = text.splitlines(keepends=True)
put(0, '''# NV5 — Dự báo chiếm dụng cổng và số phiên bắt đầu

Thực nghiệm hồi quy chuỗi thời gian 15 phút, dự báo một bước. Đây là dự báo từ lịch và trạng thái quan sát đến khung trước, không phải dự báo cả ngày tại một thời điểm.

Mapping vị trí theo từng phiên dùng `station_name,cluster_id`; mã cổng vật lý chuẩn hóa riêng. Các mốc chia nằm trong `reports/nv5_splits.json`. Chạy lần lượt; cell audit không huấn luyện, cell cuối mới fit toàn bộ mô hình.
''')
put(3, '''## 2. Đầu vào, cổng vật lý và cụm vị trí

Áp dụng mục 3.5.1: MAC viết hoa, bỏ dấu phân cách; số cổng bỏ hậu tố `.0`. Giữ nguyên parquet NV1. Mã cổng lưu sẵn phải khớp sau chuẩn hóa. `cluster_id` lấy theo Station Name của từng phiên từ bảng 47 tên trạm → 9 cụm, không lấy nhãn cụm hành vi NV2.

Cổng chuyển từ HAMILTON sang BRYANT giữ cùng định danh vật lý nhưng đổi cụm theo phiên. Phiên hợp lệ còn thiếu định danh làm dừng bước gán cụm.

**Nghĩa của mục tiêu:** occupancy là số cổng riêng biệt có phiên giao với khung, không phải phép đo đồng thời tại một thời điểm hay tỷ lệ sử dụng công suất thiết kế. Khoảng kết nối dùng `[start,end)`; mỗi cổng chỉ đếm một lần mỗi khung.

Không có lịch sử khả dụng thiết bị. Điền 0 nghĩa là không quan sát thấy phiên trong dữ liệu; không chứng minh trạm hoạt động và còn cổng trống. Không chặn dự báo theo tổng số cổng quan sát toàn lịch sử vì đây không phải sức chứa đã biết theo thời điểm.
''')
put(7, '''## 4. Kiểm soát thông tin tại thời điểm dự báo

Đối với khung t, lag và rolling chỉ dùng mục tiêu đến t−1. Rolling luôn `shift(1)` trước khi tính. Lịch sử được cập nhật bằng quan sát thật sau mỗi khung; mô hình không fit lại trên test/stress. Giao thức này giả định có quan sát kịp thời, cần kiểm chứng thêm nếu triển khai thực tế.

Lịch giờ/thứ theo America/Los_Angeles (có DST); lưới và mốc chia theo UTC. Chọn alpha Ridge và cấu hình XGBoost theo RMSE validation; test/stress không dùng chọn cấu hình. Đây là một lần chia theo thời gian, chưa phải kiểm chứng ổn định qua nhiều cửa sổ rolling-origin.

R² trên chuỗi hằng có thể bằng 1 theo quy ước thư viện, nên xuất riêng trung bình trên tất cả cụm và trên các cụm có mục tiêu không hằng. Chênh lệch nhỏ giữa mô hình chưa chứng minh khác biệt có ý nghĩa thống kê.
''')
for i in (2, 4, 6, 8, 10): n['cells'][i]['metadata']['tags'] = ['nv5-definitions']
n['cells'][12]['metadata']['tags'] = ['nv5-audit']
s=''.join(n['cells'][10]['source'])
s=s.replace('    pd.DataFrame(candidates).to_csv', '''    for label, subset in (("all_clusters", comparison), ("nonconstant_clusters", comparison.loc[~comparison.constant_target])):
        subset.groupby(["target", "split", "model"])[["MAE", "RMSE", "R2"]].mean().to_csv(out / f"summary_{label}.csv")
    pd.DataFrame(candidates).to_csv''')
s=s.replace('hashlib.sha256(Path(__file__).read_bytes()).hexdigest() if "__file__" in globals() else None', 'hashlib.sha256((ROOT / "notebooks/05_NV5_demand_forecasting.ipynb").read_bytes()).hexdigest()')
put(10,s)
p.write_text(json.dumps(n,ensure_ascii=False,indent=1)+'\n',encoding='utf-8')
