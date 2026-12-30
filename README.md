# HP-MCP-SolidWorks-vn

Cầu nối MCP giữa **Claude** và **SOLIDWORKS** (28 công cụ). Bạn nói bằng tiếng Việt, Claude dựng chi tiết, sửa kích thước, lắp ráp, đếm vật tư, xuất file ngay trong SOLIDWORKS đang mở.

> ### ⚠️ Bản thử nghiệm: CHƯA chạy trên SOLIDWORKS thật
> Tác giả không có SOLIDWORKS trên máy. Mã mới được kiểm tra bằng **SOLIDWORKS giả lập** và đối chiếu tên lệnh với tài liệu.
> - **Chỉ dùng trên file bản sao**, và tự kiểm tra lại số liệu.
> - Có SOLIDWORKS, bạn hãy chạy [bảng kiểm](#bảng-kiểm) và gửi kết quả giúp.

## Phiên bản SOLIDWORKS

| Phiên bản | Tình trạng |
|---|---|
| 2018 đến 2026 | **Dự kiến hỗ trợ, cần kiểm tra.** Chưa có phiên bản nào được chạy thử |
| 2017 trở về trước | Có thể thiếu một số lệnh |

Tên lệnh và số tham số đã đối chiếu với tài liệu API của SOLIDWORKS. **Lệnh bo góc (`sw_fillet`) phức tạp nhất, cần kiểm tra kỹ nhất.**

## Cài trọn gói cho máy khách (không cần Python)

Dành cho người đi cài hộ hoặc máy không có Python. Bộ này kèm sẵn Python và thư viện, lúc cài không cần mạng, không cần quyền quản trị, không dùng file `.bat`.

1. Tải **`HP-MCP-SolidWorks-BoCai-....zip`** ở trang [Releases](https://github.com/PHUCAK-81GL/HP-MCP-SolidWorks-vn/releases/latest), giải nén ra một thư mục. *Nút Code > Download ZIP là mã nguồn, không kèm Python.*
2. Tắt hẳn Claude (chuột phải biểu tượng Claude ở góc phải thanh Taskbar, chọn **Quit**).
3. Mở thư mục vừa giải nén, bấm vào thanh địa chỉ, gõ `cmd` rồi Enter. Dán dòng sau, chờ hiện **CAI XONG**:

   ```
   python\python.exe cai.py
   ```
4. Lưu và đóng file đang làm, mở SOLIDWORKS, rồi **tự kiểm tra trên SOLIDWORKS của máy đó** trước khi giao cho người dùng:

   ```
   python\python.exe kiem_tra.py
   ```

`kiem_tra.py` tạo file mới, dựng một khối thử, so thể tích với số tính tay, lắp ráp, đặt hình chiếu, xuất file, rồi đóng các file thử. Có 16 bước, ghi rõ bước nào đạt, bước nào chưa. Bước nào chưa đạt thì **chưa dùng việc đó** trên máy ấy. Hướng dẫn đầy đủ nằm trong file `HUONG-DAN-CAI.txt` của bộ cài.

Phần dưới đây là cách cài từ mã nguồn, dành cho máy có Python.

## Cần có trước

1. Windows 10 hoặc 11, đã cài SOLIDWORKS.
2. **Python 3.10 trở lên**: tải ở <https://www.python.org/downloads/>. Khi cài, nhớ tick ô **"Add python.exe to PATH"** ở màn hình đầu tiên.
3. **Claude Desktop** hoặc **Claude Code**.

## Cài đặt từng bước

1. Trên trang GitHub này, bấm nút xanh **Code**, chọn **Download ZIP**.
2. Bấm chuột phải vào file ZIP, chọn **Extract All** (Giải nén tất cả). *Không chạy thẳng từ trong file ZIP.*
3. **Tắt hẳn Claude**: bấm chuột phải biểu tượng Claude ở góc phải thanh Taskbar, chọn **Quit**.
4. Mở thư mục vừa giải nén, bấm đúp **`CaiDat.bat`**. Nếu Windows hiện cảnh báo màu xanh, chọn **More info**, rồi **Run anyway**.
5. Chờ đến khi hiện chữ xanh **CAI XONG**.

Trình cài chép chương trình vào `C:\HP-MCP-SolidWorks`, cài thư viện, rồi tự khai báo `hp-solidworks` với Claude. Các MCP khác giữ nguyên, file cấu hình cũ được sao lưu bên cạnh (đuôi `.bak-hpsolidworks-...`).

## Kiểm tra kết nối

1. Mở SOLIDWORKS, chờ hiện xong màn hình chính.
2. Mở Claude, tạo cuộc trò chuyện mới.
3. Gõ: **kiểm tra kết nối SOLIDWORKS**. Đúng thì Claude báo số phiên bản và tên file đang mở.

Thử tiếp: *"Tạo part mới, vẽ chữ nhật 100x50 trên mặt top, đùn 20, khoét lỗ phi 10 xuyên giữa, rồi cho biết thể tích."*

## Xử lý lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| "Chua co Python 3.10 tro len" | Cài Python, nhớ tick "Add python.exe to PATH", rồi chạy lại `CaiDat.bat` |
| "Thieu file ..." | Bạn đang chạy trong file ZIP. Giải nén ra thư mục rồi chạy lại |
| "Cai thu vien bi loi" | Kiểm tra mạng, tắt VPN/proxy, chạy lại |
| Claude không thấy công cụ `sw_...` | Tắt hẳn Claude (Quit ở góc phải Taskbar) rồi mở lại. Vẫn không có thì khai báo thủ công bên dưới |
| "Máy này chưa cài SOLIDWORKS" | Mở SOLIDWORKS một lần bằng tay rồi thử lại. Vẫn lỗi thì chạy Repair bộ cài SOLIDWORKS |
| "không thấy cửa sổ nào đang mở" dù SOLIDWORKS đang mở | SOLIDWORKS và Claude phải cùng chạy ở chế độ thường. Tắt cả hai, mở lại, **không** chọn "Run as administrator" |
| "SOLIDWORKS đang bận hoặc đang mở một hộp thoại" | Đóng hộp thoại, bấm Esc vài lần rồi thử lại |
| Mở hai phiên bản SOLIDWORKS cùng lúc | Chương trình chỉ bám vào một cửa sổ. Hãy đóng bớt, chỉ để lại một |
| "chưa đặt template mặc định" | Vào Tools > Options > System Options > Default Templates, chọn đủ Part, Assembly, Drawing |
| Lệnh treo lâu | Mở SOLIDWORKS xem có hộp thoại đang chờ bấm không |

<details>
<summary>Khai báo thủ công</summary>

Thêm vào mục `mcpServers` trong `%USERPROFILE%\.claude.json` (Claude Code) hoặc `%APPDATA%\Claude\claude_desktop_config.json` (Claude Desktop):

```json
"hp-solidworks": {
  "type": "stdio",
  "command": "C:\\HP-MCP-SolidWorks\\.venv\\Scripts\\python.exe",
  "args": ["C:\\HP-MCP-SolidWorks\\server.py"]
}
```
</details>

**Cập nhật:** tải ZIP mới và chạy lại `CaiDat.bat`. **Gỡ:** bấm đúp `GoCai.bat`.

## Danh sách công cụ

| Nhóm | Công cụ |
|---|---|
| Kết nối, file | `sw_ping`, `sw_new_document`, `sw_open`, `sw_save_new`, `sw_export`, `sw_screenshot` |
| Dựng chi tiết | `sw_sketch`, `sw_extrude`, `sw_cut`, `sw_revolve`, `sw_list_edges`, `sw_fillet`, `sw_chamfer` |
| Thông số | `sw_list_features`, `sw_list_dimensions`, `sw_set_dimension`, `sw_get_properties`, `sw_set_property`, `sw_set_material`, `sw_mass_properties` |
| Lắp ráp | `sw_add_component`, `sw_list_components`, `sw_mate_planes`, `sw_bom` |
| Bản vẽ 2D | `sw_add_standard_views`, `sw_drawing_scale` |
| Cần xác nhận | `sw_delete_feature`, `sw_run_python` |

**Đơn vị:** nhập và trả về mm, độ, kg. SOLIDWORKS dùng mét và radian bên trong, chương trình tự đổi. Riêng STL theo đơn vị bạn đặt trong phần Export Options.

## Chốt an toàn

- Không ghi đè file nào: lưu và xuất luôn ra file mới. Muốn lưu vào file gốc, bạn tự bấm Ctrl+S.
- Sau mỗi lệnh dựng, chương trình đo lại thể tích; feature hỏng thì tự xóa và báo lỗi.
- Đổi kích thước làm hỏng mô hình thì tự trả về giá trị cũ.
- Xóa feature và chạy mã tự do phải có xác nhận.
- Bước xác nhận là chốt nhắc Claude hỏi bạn, không phải khóa tuyệt đối: đọc kỹ trước khi bấm cho phép, nhất là với `sw_run_python`.
- Chương trình chỉ nói chuyện với SOLIDWORKS trên máy bạn, không tự gửi file đi đâu. Số liệu mà công cụ đọc ra sẽ hiện trong cuộc trò chuyện với Claude.

## Bảng kiểm

Cách nhanh: chạy `kiem_tra.py` (xem mục cài trọn gói) rồi gửi file trong thư mục `ket-qua`. Bảng dưới để kiểm bằng tay qua Claude.

Dành cho người có SOLIDWORKS. Làm trên file mới, không dùng file công việc. Chép bảng này, điền kết quả rồi gửi vào mục **Issues** của trang GitHub này. Ghi kèm: phiên bản SOLIDWORKS, ngôn ngữ cài đặt, phiên bản Windows.

| # | Nói với Claude | Kết quả đúng | Đạt? |
|---|---|---|---|
| 1 | Kiểm tra kết nối SOLIDWORKS | Đúng số phiên bản | |
| 2 | Part mới, chữ nhật 100x50 trên mặt top, đùn 20 | Hộp 100x50x20, thể tích 100000 mm³ | |
| 3 | Vẽ tròn phi 10 giữa mặt top, cắt xuyên hết | Thể tích giảm khoảng 1570,8 mm³ | |
| 4 | Cắt sâu 5 mm từ một sketch khác | Cắt vào vật liệu, đúng chiều sâu | |
| 5 | Đùn từ mặt front, right; đùn âm; đùn đối xứng; dời mặt đầu 10 mm | Đúng phía theo hộp bao báo ra | |
| 6 | Liệt kê cạnh, bo một cạnh đứng R5 | Đúng cạnh, đúng bán kính (kiểm tra kỹ) | |
| 7 | Vát một cạnh khác 2 mm, 45 độ | Đúng cạnh | |
| 8 | Part mới: xoay biên dạng quanh centerline 360 độ, rồi 90 độ | Đúng kích thước | |
| 9 | Liệt kê kích thước, sửa chiều cao thành 30 | Hộp cao 30 | |
| 10 | Gán vật liệu Plain Carbon Steel, đọc khối lượng | Khớp Evaluate > Mass Properties | |
| 11 | Đọc và sửa Description | Khớp hộp thoại Properties | |
| 12 | Lưu part, lưu lại đúng tên đó | Lần hai bị từ chối | |
| 13 | Assembly mới: chèn 2 part, ghép mặt trùng, ghép cách 50 mm | Đúng vị trí | |
| 14 | Đọc BOM khi có một chi tiết bị suppress | Đúng số lượng, có nêu phần bỏ qua | |
| 15 | Drawing A3: 3 hình chiếu góc thứ nhất, tỷ lệ 1:2, xuất PDF | Đúng hình, file mở được | |
| 16 | Xuất STEP; chụp ảnh khung nhìn | Mở lại đúng kích thước; có ảnh | |
| 17 | Xóa một feature | Claude hỏi trước | |

## Dành cho người biết lập trình

Python + COM (`SldWorks.Application`), gọi theo tên lúc chạy. `sw_com.py`: lớp gọi COM, thử lại khi bận, đổi mã lỗi thành lời.

- `server.py`: các công cụ. `register.py`: khai báo với Claude.
- `cai.py`, `kiem_tra.py`: trình cài và tự kiểm tra của bộ trọn gói. `dong-goi/dong_goi.py`: dựng bộ trọn gói từ Python bản nhúng của python.org.
- `tests/`: SOLIDWORKS giả lập và bộ test (chạy trong thư mục đã giải nén).

```powershell
C:\HP-MCP-SolidWorks\.venv\Scripts\python.exe -m unittest discover -s tests
```

Giấy phép MIT. SOLIDWORKS là thương hiệu của Dassault Systèmes SolidWorks Corporation; dự án này không thuộc Dassault Systèmes.
