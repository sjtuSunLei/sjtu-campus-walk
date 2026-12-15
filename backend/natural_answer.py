"""Small text normalization shared by the Agent response parser."""
import re

def clean_summary(text):
    text = re.sub(r'^\s*#{1,6}\s*', '', text, flags=re.M)
    text = re.sub(r'^\s*[-*+]\s+', '', text, flags=re.M)
    text = text.replace('**', '').replace('__', '')
    text = re.sub(r'\s*\|\s*', '；', text)
    text = re.sub(r'(?<=[\u4e00-\u9fff]),(?=[\u4e00-\u9fff])', '，', text)
    text = re.sub(r'(?<=[\u4e00-\u9fff]);(?=[\u4e00-\u9fff])', '；', text)
    text = re.sub(r'(?<=[\u4e00-\u9fff]):(?=[\u4e00-\u9fff])', '：', text)
    text = re.sub(r'(?<=[\u4e00-\u9fff])\?(?=\s|$)', '？', text)
    text = re.sub(r'(?<=[\u4e00-\u9fff])!(?=\s|$)', '！', text)
    text = re.sub(r'(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])', '', text)
    text = re.sub(r'\s+([，。！？；：])', r'\1', text)
    return text.strip()
