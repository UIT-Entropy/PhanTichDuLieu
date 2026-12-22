import fs from 'node:fs/promises';
import {Workbook, SpreadsheetFile, FileBlob} from '@oai/artifact-tool';

// Run from repository root after exporting dashboard/data.js.
const file = 'report/Nhom27_Workbook.xlsx';
const old = await SpreadsheetFile.importXlsx(await FileBlob.load(file));
const dictionary = old.worksheets.getItem('Từ điển').getRange('A2:F32').values;
dictionary.find(row=>row[1]==='languages')[4]='Các ngôn ngữ được liệt kê trên Steam Store.';
const script = await fs.readFile('dashboard/data.js','utf8');
const data = JSON.parse(script.slice(script.indexOf('{'),script.lastIndexOf('}')+1));
const w = Workbook.create();
const specs = [];
function list(name,header,rows,widths,height=30) {
  const sheet=w.worksheets.add(name);
  const last=String.fromCharCode(64+widths.length);
  const address='A1:'+last+(rows.length+1);
  const range=sheet.getRange(address);
  range.values=[header,...rows];
  sheet.tables.add(address,true,'Steam_'+specs.length).style='TableStyleMedium2';
  range.format.font={name:'Calibri',size:11,color:'#172141'};
  range.format.wrapText=true;
  range.format.rowHeight=height;
  range.format.verticalAlignment='center';
  widths.forEach((n,i)=>sheet.getCell(0,i).format.columnWidth=n);
  const head=sheet.getRange('A1:'+last+1);
  head.format.fill='#243D70';
  head.format.font={bold:true,color:'#FFFFFF',size:11};
  head.format.rowHeight=34;
  sheet.freezePanes.freezeRows(1);
  specs.push([name,last,rows.length+1]);
  return sheet;
}
function formula(sheet,col,end,expression,format) {
  const cells=sheet.getRange(col+'2:'+col+end);
  cells.formulas=Array.from({length:end-1},(_,i)=>[expression(i+2)]);
  cells.setNumberFormat(format);
}

list('Nhật ký',['Bước','Câu hỏi của studio','Cách đối chiếu','Nguồn hoặc kết quả'],[
['01  Phát hành','Có nên dời lịch từ cuối tuần sang ngày thường?','So tỷ lệ đạt 100.000 owners trong từng giai đoạn.','Lịch ra mắt'],
['02  Bản dịch','Studio có nên dịch toàn bộ game sang tiếng Việt?','So sánh tỷ lệ đạt 100.000 owners giữa các game có và không ghi tiếng Việt trong từng nhóm ngôn ngữ.','Hỗ trợ tiếng Việt'],
['03  Thu thập','Mỗi dòng đại diện cho điều gì?','Ghép dữ liệu theo AppID từ SteamSpy, Store và User Reviews. 82.521 mã ứng viên từ danh mục. Mốc theo dõi 21.913 game, chốt 21.934 sau khi chạy tiếp và khôi phục cache.','Data.csv và steamspy_catalog.zip'],
['04  Mẫu','Game ra mắt sớm có lợi thế gì?','Tách theo năm vì owners tích lũy theo thời gian. Giữ cả game chưa có review.','Năm và Từ điển'],
['05  Hồi quy','Chênh lệch còn sau khi xét các biến khác?','Giữ game khai báo 1–29 ngôn ngữ và đủ thông tin tính năng. Dùng hồi quy logistic với sai số chuẩn HC3.','Hồi quy và Biến dẫn xuất'],
['06  Phân loại','Có thể nhận diện từng game ở các năm sau?','Tune trên năm cuối tập train, sau đó học lại và chấm năm kế tiếp. So F1-macro qua bốn lượt.','Mô hình, Đối chứng MLP và Kiểm tra'],
['07  Thử nghiệm','Studio nên thử gì trước?','So wishlist trên 1.000 lượt xem demo theo lịch. Thử bản dịch hướng dẫn trước khi dịch cả game.','Đề xuất, chưa chạy thử nghiệm']
],[22,38,63,32],58);

const audit=list('Chốt CSV',['Kết quả theo AppID','Mốc theo dõi','Chạy tiếp','Cache','Tổng'],
  data.eligibility.map(r=>[r.decision,r.at_21913,r.resumed,r.cache,null]),[55,20,16,13,16],32);
formula(audit,'E',8,i=>'=SUM(B'+i+':D'+i+')','#,##0');
audit.getRange('A10:A12').values=[['Tổng game qua bước lọc loại và năm'],['Loại theo phạm vi sản phẩm'],['Loại do thiếu trường bắt buộc']];
for(const col of ['B','C','D','E']){
  audit.getRange(col+'10:'+col+'12').formulas=[
    ['=SUM('+col+'2:'+col+'8)'],['=SUM('+col+'2:'+col+'3)'],['=SUM('+col+'4:'+col+'7)']];
}
audit.getRange('B2:E12').setNumberFormat('#,##0');
audit.getRange('A8:E8').format.fill='#DAE7F8';
audit.getRange('A14:E14').merge();
audit.getRange('A14').values=[['Mỗi AppID tính một lần. Loại ngoài phạm vi trước, sau đó xét tổ hợp trường thiếu trên các game còn lại.']];
list('Kiểm tra dữ liệu',['Nguồn','Kiểm tra','Số lượng','Xử lý hoặc diễn giải'],
  data.quality.map(r=>[r.source,r.check,r.count,r.action]),[21,40,17,54],38);
const flow=list('Chọn mẫu',['Điều kiện hồi quy','Loại ở bước này','Còn lại','Nhóm cao','Tỷ lệ cao'],
  data.sampleFlow.map(r=>[r.step,r.excluded,r.games,r.high,null]),[33,23,18,18,19]);
formula(flow,'E',5,i=>'=D'+i+'/C'+i,'0.00%');
flow.getRange('B2:D5').setNumberFormat('#,##0');
flow.getRange('A7:E7').merge();
flow.getRange('A7').values=[['Giới hạn 1–29 ngôn ngữ chỉ áp dụng cho hồi quy nhị phân. Phân loại dùng toàn bộ game.']];
flow.getRange('A8:E8').merge();
flow.getRange('A8').values=[['Xem bảng Chốt CSV để phân biệt số game qua lọc ban đầu và số game đủ thông tin phân tích.']];
function comparison(name,rows,group,flag,labels) {
  const keys=[...new Set(rows.map(r=>r[group]))];
  const body=[];
  for (const key of keys) {
    for (const value of [false,true]) {
      const r=rows.find(x=>x[group]===key && x[flag]===value);
      body.push([key,labels[Number(value)],r.high,r.games,null,null]);
    }
  }
  for(const label of labels)body.push(['Toàn mẫu',label,null,null,null,null]);
  const tab=list(name,[name==='Lịch ra mắt'?'Giai đoạn':'Số ngôn ngữ','Nhóm đối chiếu','Đạt 100.000','Tổng game','Tỷ lệ đạt','Nhóm 2 trừ nhóm 1 (điểm %)'],body,[21,28,18,18,17,29]);
  const n=body.length+1;
  for(const col of ['C','D']){
    for(let i=0;i<2;i++){
      const cells=keys.map((k,j)=>col+(2+2*j+i));
      tab.getRange(col+(n-1+i)).formulas=[['=SUM('+cells.join(',')+')']];
    }
  }
  formula(tab,'E',n,i=>'=C'+i+'/D'+i,'0.0%');
  for(let i=3;i<=n;i+=2)tab.getRange('F'+i).formulas=[['=(E'+i+'-E'+(i-1)+')*100']];
  tab.getRange('F2:F'+n).setNumberFormat('+0.0;-0.0;0.0');
  tab.getRange('C2:D'+n).setNumberFormat('#,##0');
  tab.getRange('A'+(n-1)+':F'+n).format.fill='#DAE7F8';
}
comparison('Lịch ra mắt',data.periods,'period','weekend',['Ngày thường','Cuối tuần']);
comparison('Hỗ trợ tiếng Việt',data.languages,'languages','vietnamese',['Không ghi tiếng Việt','Có ghi tiếng Việt']);
const odds=list('Hồi quy',['Đặc điểm','Nhóm tham chiếu','Game','OR','KTC 95% dưới','KTC 95% trên','Diễn giải'],data.odds.map(r=>[
 r.variable==='weekend'?'Cuối tuần':'Có ghi tiếng Việt',r.variable==='weekend'?'Ngày thường':'Không ghi tiếng Việt',r.n,r.odds_ratio,r.ci_low,r.ci_high,
 r.ci_high<1?'Odds thấp hơn nhóm tham chiếu':r.ci_low>1?'Odds cao hơn nhóm tham chiếu':'Khoảng tin cậy chứa 1'
]),[22,26,13,12,17,17,36],42);
odds.getRange('D2:F3').setNumberFormat('0.00');
odds.getRange('C2:C3').setNumberFormat('#,##0');
const yearRows=[];
for(let year=data.settings.firstYear;year<=data.settings.lastYear;year++){
  const games=data.games.filter(g=>g.year===year);
  yearRows.push([year,...[0,1,2].map(t=>games.filter(g=>g.tier===t).length),null,null]);
}
const years=list('Năm',['Năm phát hành','Thấp','Trung bình','Cao','Tổng','Tỷ lệ cao'],yearRows,[23,18,18,18,18,18]);
formula(years,'E',yearRows.length+1,i=>'=SUM(B'+i+':D'+i+')','#,##0');
formula(years,'F',yearRows.length+1,i=>'=D'+i+'/E'+i,'0.0%');
const cv=list('Mô hình',['Mô hình','F1 2020','F1 2021','F1 2022','F1 2023','F1 trung bình','Độ lệch chuẩn','Recall cao TB'],data.cv.map(r=>[r.model,...data.folds.filter(f=>f.model===r.model).sort((a,b)=>a.year-b.year).map(f=>f.macro_f1),null,null,r.recall_high]),[28,13,13,13,13,19,20,19]);
const lastCV = data.cv.length + 1;
formula(cv,'F',lastCV,i=>'=AVERAGE(B'+i+':E'+i+')','0.000');
formula(cv,'G',lastCV,i=>'=STDEV(B'+i+':E'+i+')','0.000');
cv.getRange('B2:E'+lastCV).setNumberFormat('0.000');
cv.getRange('H2:H'+lastCV).setNumberFormat('0.0%');
const study=list('Đối chứng MLP',['Năm','MLP','MLP bỏ ReLU','Một lớp tuyến tính','MLP trừ MLP bỏ ReLU'],
  data.ablation.map(r=>[r.year==='Mean'?'Trung bình':r.year,r.MLP,r['No ReLU'],r.Linear,null]),[19,16,21,24,29]);
for(const col of ['B','C','D']) study.getRange(col+'6').formulas=[['=AVERAGE('+col+'2:'+col+'5)']];
formula(study,'E',6,i=>'=B'+i+'-C'+i,'0.0000');
study.getRange('B2:D6').setNumberFormat('0.0000');
const c=data.comparison;
const test=list('Kiểm tra',['Mô hình','Tập test','Số game','F1-macro','Đúng nhóm cao','Thực tế cao','Recall cao'],[
 ['Logistic Regression','2024–2025',data.studio.test,c.logistic_f1,c.logistic_hits,c.high_games,null],
 ['MLP','2024–2025',data.studio.test,c.mlp_f1,c.mlp_hits,c.high_games,null]],[27,19,16,16,20,18,18]);
test.getRange('D2:D3').setNumberFormat('0.000');
formula(test,'G',3,i=>'=E'+i+'/F'+i,'0.0%');
test.getRange('A6:D7').values=[['F1-macro','Chênh lệch','KTC dưới','KTC trên'],['MLP trừ Logistic',null,c.ci_low,c.ci_high]];
test.getRange('B7').formulas=[['=D3-D2']];
test.getRange('B7:D7').setNumberFormat('0.00000');
test.getRange('A6:D6').format.fill='#DAE7F8';
test.getRange('A9:G9').merge();
test.getRange('A9').values=[['Khoảng tin cậy 95% từ 2.000 lượt bootstrap ghép cặp theo game.']];
list('Biến dẫn xuất',['Biến','Cách tính','Ý nghĩa'],[
 ['tier','Phân nhóm theo cận dưới SteamSpy.','Nhãn phân loại ba mức owners.'],
 ['high_popularity','1 nếu owners_min ≥ 100.000, còn lại bằng 0.','Biến phụ thuộc của hồi quy logistic nhị phân.'],
 ['weekend','Thứ bảy hoặc chủ nhật theo release_date.','So với ngày thường trong cùng giai đoạn.'],
 ['vietnamese','Vietnamese xuất hiện trong languages.','Nhãn trên Store, không cho biết quốc gia người chơi.'],
 ['band','Đếm số ngôn ngữ theo khoảng 0–9, 10–19, 20–29 và 30+.','Mô tả toàn mẫu. Hồi quy chỉ dùng 1–29 ngôn ngữ.'],
 ['release_year','Lấy năm từ ngày phát hành.','Kiểm soát tuổi game, chia theo thời gian.'],
 ['log_price, is_free','ln(1 + giá niêm yết USD) và biến chỉ báo game miễn phí.','Giảm lệch phải và tách game miễn phí.'],
 ['content_genres','Tách các nhãn thể loại. Một game có thể thuộc nhiều nhóm.','So sánh khi giữ các nhãn thể loại cố định.'],
 ['has_coop, has_multiplayer','Lấy từ categories. Loại danh sách trống khỏi mẫu hồi quy.','Kiểm soát khác biệt về tính năng.']
],[36,59,56],46);
const initial = data.inputSummary;
list('Trước khi lọc',['Trường bắt buộc','Số game thiếu','Số game đã kiểm tra'],
  data.requiredFields.map(r=>[r.field,r.missing,r.checked]),[36,24,29]);
const counts = list('EDA đầu vào',['Chỉ tiêu','Số lượng','Cách đọc'],[
  ['Số dòng',initial.rows,'Sau bước chọn game, trước chuẩn hóa và tạo biến.'],
  ['Số cột',initial.columns,'Các cột có sẵn trong Data.csv.'],
  ['Ô trống',initial.blank_cells,'Ô trống hoặc chỉ chứa khoảng trắng. Không tính 0 hay [].'],
  ['Dòng có ô trống',initial.affected_rows,'Một dòng có thể thiếu nhiều trường.'],
  ['Dòng đủ tất cả các cột',null,'Xóa tất cả dòng có ô trống sẽ làm mất phần lớn mẫu.'],
  ['Dòng trùng hoàn toàn',initial.duplicate_rows,'Đếm lần lặp từ lần thứ hai trên toàn bộ cột.'],
  ['AppID trùng',initial.duplicate_ids,'Đếm lần lặp từ lần thứ hai của AppID.'],
  ['Tên dùng chung',initial.repeated_names,'Số tên xuất hiện ở nhiều dòng.'],
  ['Dòng mất nếu gộp theo tên',initial.extra_names,'Dùng AppID để phân biệt game.'],
  ['Game miễn phí thiếu mức giảm',initial.free_missing_discount,'Không tự điền 0 vào discount_percent.']
],[38,18,65],34);
counts.getRange('B6').formulas=[['=B2-B5']];
const profile = list('31 cột đầu vào',['Cột CSV','Ô trống','Tỷ lệ trống','Danh sách rỗng []','Giá trị phân biệt','Số dòng'],
 data.inputFields.map(f=>[f.field,f.blank,null,f.empty_list,f.distinct,initial.rows]),[40,15,18,22,22,16]);
formula(profile,'C',data.inputFields.length+1,i=>'=B'+i+'/F'+i,'0.000%');
list('Từ điển',['STT','Cột sau xử lý','Kiểu','Phạm vi','Ý nghĩa','Ô trống'],dictionary,[10,39,17,30,49,14],49);
w.recalculate();
await (await SpreadsheetFile.exportXlsx(w)).save(file);
console.log(specs);
