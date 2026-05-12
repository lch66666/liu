import zipfile
import os
from PIL import Image
from docx import Document
from docx.oxml.ns import qn


def extract_images_from_docx(docx_path, output_dir):
    """
    从 .docx 文件中按阅读顺序提取所有图片，并保存到 output_dir。
    返回按顺序排列的图片路径列表。
    """
    # 1. 打开文档
    doc = Document(docx_path)

    # 2. 收集文档中所有图片的 rId（按遍历顺序）
    ordered_rIds = []
    for element in doc.element.body:
        # 处理段落
        if element.tag == qn('w:p'):
            for drawing in element.findall('.//' + qn('w:drawing')):
                blip = drawing.find('.//' + qn('a:blip'))
                if blip is not None:
                    r_id = blip.get(qn('r:embed'))
                    if r_id:
                        ordered_rIds.append(r_id)
        # 处理表格（如果需要提取表格内的图片）
        elif element.tag == qn('w:tbl'):
            for drawing in element.findall('.//' + qn('w:drawing')):
                blip = drawing.find('.//' + qn('a:blip'))
                if blip is not None:
                    r_id = blip.get(qn('r:embed'))
                    if r_id:
                        ordered_rIds.append(r_id)

    # 3. 从 docx 包中读取 media 文件，并建立 rId 到文件名的映射
    rId_to_filename = {}
    with zipfile.ZipFile(docx_path, 'r') as z:
        # 读取关系文件 word/_rels/document.xml.rels
        if 'word/_rels/document.xml.rels' in z.namelist():
            with z.open('word/_rels/document.xml.rels') as rels_file:
                import xml.etree.ElementTree as ET
                tree = ET.parse(rels_file)
                root = tree.getroot()
                for rel in root.findall(
                        './/{http://schemas.openxmlformats.org/package/2006/relationships}Relationship'):
                    rel_id = rel.get('Id')
                    target = rel.get('Target')
                    if target and target.startswith('media/'):
                        rId_to_filename[rel_id] = target  # 例如 "media/image1.png"

    # 4. 按顺序提取图片
    image_paths = []
    with zipfile.ZipFile(docx_path, 'r') as z:
        for r_id in ordered_rIds:
            filename = rId_to_filename.get(r_id)
            if filename:
                # 提取文件名（如 image1.png）
                base_name = os.path.basename(filename)
                out_path = os.path.join(output_dir, base_name)
                with z.open(f"word/{filename}") as source, open(out_path, 'wb') as target:
                    target.write(source.read())
                image_paths.append(out_path)
            else:
                print(f"警告: 未找到 rId={r_id} 对应的文件")

    return image_paths

def batch_recognize(file_path, recognizer, output_txt):
    """
    批量识别 Word 文档中的验证码图片
    仅支持 .docx 格式
    """
    temp_dir = "temp_images"
    os.makedirs(temp_dir, exist_ok=True)
    image_paths = []
    try:
        if not file_path.endswith('.docx'):
            raise ValueError("不支持的文件类型，请上传 .docx 文件")

        image_paths = extract_images_from_docx(file_path, temp_dir)

        if not image_paths:
            raise ValueError("文档中未提取到任何图片")

        results = []
        for img_path in image_paths:
            img = Image.open(img_path)
            result = recognizer.rec_image(img)
            results.append(result)

        with open(output_txt, 'w', encoding='utf-8') as f:
            for res in results:
                f.write(res + '\n')
        return results
    finally:
        for img in image_paths:
            try:
                os.remove(img)
            except OSError:
                pass
        try:
            os.rmdir(temp_dir)
        except OSError:
            pass