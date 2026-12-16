"""Download and build the public SJTU official-source knowledge bundle."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.knowledge.text import comparison_content, plain_text, sha256

DATA = ROOT / 'knowledge'
EVIDENCE = DATA / 'evidence'

SOURCES = [
    {
        'id': 'official-welcome-2026-registration',
        'title': '2026级本科新生报到注册须知',
        'publisher': '上海交通大学迎新网',
        'url': 'https://welcome.sjtu.edu.cn/info/1026/1503.htm',
        'published_at': '2026-07-22',
        'filename': 'welcome-2026-registration.html',
        'comparison': {
            'mode': 'html_region',
            'start': '2026级本科新生报到注册须知',
            'end': '以上安排若有新的变化，将另行通知。',
        },
    },
    {
        'id': 'official-library-fresh-2026',
        'title': '上海交通大学图书馆新生指南（2026）',
        'publisher': '上海交通大学图书馆',
        'url': 'https://www.lib.sjtu.edu.cn/fresh/xinsheng.html',
        'published_at': None,
        'filename': 'library-fresh-2026.html',
        'comparison': {
            'mode': 'html_region',
            'start': '图书馆是什么-为什么要好好利用图书馆',
            'end': '点击下载新生手册',
        },
    },
    {
        'id': 'official-campus-card-lost',
        'title': '校园卡挂失解挂',
        'publisher': '上海交通大学网络信息中心',
        'url': 'https://net.sjtu.edu.cn/info/1194/2739.htm',
        'published_at': '2025-01-16',
        'filename': 'campus-card-lost.html',
        'comparison': {
            'mode': 'html_region',
            'start': '校园卡挂失解挂',
            'end': '自助设备位置图',
        },
    },
    {
        'id': 'official-campus-card-replace',
        'title': '校园卡补办',
        'publisher': '上海交通大学网络信息中心',
        'url': 'https://net.sjtu.edu.cn/info/1194/2738.htm',
        'published_at': '2026-04-24',
        'filename': 'campus-card-replace.html',
        'comparison': {
            'mode': 'html_region',
            'start': '校园卡遗失后，请第一时间进行挂失',
            'end': '校园卡服务位置图',
        },
    },
    {
        'id': 'official-campus-card-recharge',
        'title': '校园卡充值',
        'publisher': '上海交通大学网络信息中心',
        'url': 'https://net.sjtu.edu.cn/info/1194/3226.htm',
        'published_at': '2024-12-10',
        'filename': 'campus-card-recharge.html',
        'comparison': {
            'mode': 'html_region',
            'start': '方式一 “交我办”App充值',
            'end': '在每天的23点到次日5点，请不要做校园卡充值。',
        },
    },
    {
        'id': 'official-ourhome-dorm-info',
        'title': '上海交通大学学生宿舍楼栋介绍与服务设施',
        'publisher': '上海交通大学家园网',
        'url': 'https://ourhome.sjtu.edu.cn/article/98',
        'published_at': None,
        'filename': 'ourhome-dorm-info.html',
        'comparison': {
            'mode': 'html_region',
            'start': '楼栋介绍',
            'end': '提供各楼的水、电、房屋、家具等设施的维修服务，紧急情况实行24小时服务制度。',
        },
    },
    {
        'id': 'official-ourhome-home',
        'title': '交大家园网物业服务与园区指南',
        'publisher': '上海交通大学家园网',
        'url': 'https://ourhome.sjtu.edu.cn/',
        'published_at': None,
        'filename': 'ourhome-home.html',
        'comparison': {
            'mode': 'html_region',
            'start': '物业服务',
            'end': '网络申请',
        },
    },
    {
        'id': 'official-network-wireless',
        'title': '上海交通大学校园无线网络服务说明',
        'publisher': '上海交通大学网络信息中心',
        'url': 'https://net.sjtu.edu.cn/xxfw/wxwl.htm',
        'published_at': None,
        'filename': 'network-wireless.html',
        'comparison': {
            'mode': 'html_region',
            'start': '服务名称：无线网络',
            'end': 'SJTU和SJTU-Guest目前的覆盖范围仅限于校内及校区间通勤车。',
        },
    },
    {
        'id': 'official-hospital-home',
        'title': '上海交通大学校医院服务信息',
        'publisher': '上海交通大学校医院',
        'url': 'https://hospital.sjtu.edu.cn/web/index',
        'published_at': None,
        'filename': 'hospital-home.html',
        'comparison': {
            'mode': 'html_region',
            'start': '闵行校区 地址：位于2号门附近',
            'end': '下午：13:30-16:45',
        },
    },
    {
        'id': 'official-hospital-insurance-2027',
        'title': '2027年度大学生城乡居民基本医疗保险参保缴费通知',
        'publisher': '上海交通大学校医院',
        'url': 'https://hospital.sjtu.edu.cn/web/news/view/xxfbtzgg/266684208221655040',
        'published_at': '2026-11-27',
        'filename': 'hospital-insurance-2027.txt',
        'format': 'text',
        'local': True,
        'comparison': {'mode': 'bytes'},
    },
    {
        'id': 'official-hospital-settlement-2026',
        'title': '关于居民医保就医结算操作介绍（大学生版 2026年11月）',
        'publisher': '上海交通大学校医院',
        'url': 'https://hospital.sjtu.edu.cn/web/download/fileDownload/265792450453442560/265849591499460608',
        'published_at': '2026-11-25',
        'filename': 'hospital-settlement-2026.txt',
        'format': 'text',
        'local': True,
        'comparison': {'mode': 'bytes'},
    },
    {
        'id': 'official-hospital-rules-2026',
        'title': '上海交通大学学生健康管理及医疗保障细则（2026年版）',
        'publisher': '上海交通大学校医院',
        'url': 'https://hospital.sjtu.edu.cn/web/download/fileDownload/265791287867871232/265849455297826816',
        'published_at': '2026-11-25',
        'filename': 'hospital-rules-2026.txt',
        'format': 'text',
        'local': True,
        'comparison': {'mode': 'bytes'},
    },
]

QUOTES = {
    'arrival-registration': (
        '1.报到注册时间： 202 6 年 8 月 25 日 8:00-16:00 。 '
        '2.报到注册方式：本科新生 至 上海交通大学闵行校区各入住住宿楼栋 及各录取学院 '
        '扫码 刷脸 报到注册 ，请携带录取通知书和身份证 。'
    ),
    'arrival-jaccount': (
        '3 .新生来校报到前请务必在迎新网完成jAccount帐号注册，并登录“交我办App”，'
        '在“新生—我的入学清单”完成思源码 领取 、信息采集、新生宿舍需求调研、学费缴纳、'
        '健康 状态调研 等相关业务办理。'
    ),
    'arrival-green-channel': (
        '如果学生家庭经济困难，难以在报到前完成学费缴纳，可通过 “绿色通道”办理暂缓缴费入学'
        '（暂缓缴费额度最高为2万元人民币，申请国家助学贷款的新生也需申请绿色通道），'
        '待学校审核通过后，可直接报到入学。'
    ),
    'arrival-dorm-key': (
        '新生先期订购的生活代办用品已放入宿舍的橱柜中，请在宿舍管理员处领取宿舍钥匙，'
        '并清点代办用品是否齐全，如有缺少请立即与宿舍管理员联系。'
    ),
    'arrival-english-test': (
        '我校将在新生进校后组织英语水平测试，入校后请关注考试的具体安排，'
        '并于规定时间前往考场参加考试。'
    ),
    'arrival-records': (
        '户口迁移手续、党团组织关系将在开学后另行办理，请在办理前妥善保存好户口迁移证、'
        '党团员档案等重要材料。'
    ),
    'arrival-campus-card': (
        '校园卡和思源码集成了校园身份认证和支付等功能，思源码可自行在 “交我办App”'
        '申领并开通支付功能，校园卡在入学后按学院通知领取并妥善保存。'
    ),
    'arrival-bank-card': (
        '新生自报到日至 9月13日，请携本人有效身份证件前往闵行校区学生中心现场办理银行卡'
        '（上海交通大学-中国银行联名借记卡），在校期间各类奖助学金、补贴等都将通过该银行卡发放。'
    ),
    'arrival-help': (
        '如在报到过程中遇到疑问或困难，请及时到 所属院系教务办公室或行政楼 B112'
        '教务处注册与学务中心办公室 寻求帮助或咨询。'
    ),
    'library-hours': (
        '开放时间-什么时候可以去图书馆 周一至周日8:00-22:30 点击进入 座位预约系统 '
        '逢节假日或特殊情况另行通知，请关注“ 图书馆主页 ”、微信公众号'
        '（“上海交通大学图书馆”）或现场导引标识通告。'
    ),
    'library-loan-table': (
        '我可以借几本书 读者类型 借阅册数 外借周期 续借次数 续借周期 预约册数 权限 '
        '计划内学生 无限 30天 无限 30天 无限 借阅'
    ),
    'library-reservation': (
        '如何预约图书 预约后可在各分馆取书（不含医学院分馆与院系分馆）'
        '（处理时间2-3个工作日） “已外借”图书，寒暑假暂停预约 预约图书在预约架上保留1周'
    ),
    'library-locations': (
        '馆藏布局-不同类型的书要到哪里去借 主馆 理工生医农政法综合馆 '
        '举例：数学书、计算机书 包玉刚馆 人文社科综合馆 举例：文学书、英语书'
    ),
    'library-contact': (
        '问题咨询-遇到问题，我应该怎么办 线上咨询： 交我办你问我答 咨询专栏 '
        '现场咨询： 总服务台 电话咨询：34206188（总服务台），34206428（馆办公室）'
    ),
    'library-resources': (
        '资源检索-思源探索 (OurExplore) > 一站式资源发现和获取平台 '
        '检索范围：馆藏中外文纸质资源、中文电子资源、外文电子资源'
    ),
    'campus-card-lost': (
        '方法一 “交我办”PC版 （https://my.sjtu.edu.cn） 前往“ 信息服务-校园卡-校园卡查询、挂失 ”，'
        '进行挂失解挂。 方法二 “交我办”App 前往“信息服务-我的校园卡”，进行挂失解挂。 '
        '方法三 校园卡自助设备 前往闵行校区（网络信息中心、学生中心大楼）自助机'
        '以及徐汇校区（网络信息中心）自助机以及各餐厅的圈存机等自助设备，进行挂失。'
    ),
    'campus-card-replace': (
        '校园卡遗失后，请第一时间进行挂失！ 校园卡补办推荐以下两种方式， '
        '建议通过"交我办"App自助办卡方式办理 方式 途径 备注 自助办理 方式一 '
        '交我办 App- 信息服务 - 校园卡 - 自助办卡 凭六位预约码 至自助机取卡 无需输入校园卡密码 '
        '注：目前 可在闵行校区/徐汇校区 网络信息中心和闵行学生中心大楼 自助机取卡 '
        '方式二 自助机 自助机->自助办卡->补办卡 ①需输入学工号 + 校园卡密码 '
        '②刷身份证 + 校园卡密码 （ 二选其一） ③交我办扫码'
    ),
    'campus-card-recharge': (
        '方式一 “交我办”App充值 前往“信息服务-校园卡-校园卡充值”，完成充值。 '
        '方式二 支付宝充值 在支付宝中搜索“校园一卡通”，选择学校“上海交通大学”，'
        '填写姓名和校园卡卡号，即可完成充值。 方式三 现金充值 前往校内校园卡充值点充值。 '
        '（ 校园卡充值点：闵行校区：第一餐饮大楼旁；徐汇校区：研一楼。 ） '
        '注： 1、充值后，请前往食堂实体卡消费机具上刷卡（无需消费），'
        '充值金额（账户余额）同步到校园卡后就可正常使用。 '
        '2、 在每天的23点到次日5点，请不要做校园卡充值。'
    ),
    'dorm-facilities': (
        '学生公寓服务设施 A. 每幢楼设置一间驻楼辅导员工作室，驻楼辅导员住宿在工作室，'
        '开展楼栋党团活动，为本楼学生提供咨询，帮助学生解决困难困惑。 '
        'B. 各楼底楼设有阅览室，并为学生订阅主要报刊杂志。 '
        'C. 学生宿舍各楼设管理服务室，配有微波炉。 D. 学生宿舍底楼设有开水箱和洗衣机。 '
        'E. 各宿舍楼外设自行车停放场地。 F. 每间房间开通有线和无线网络。 '
        'G. 各楼设门卫值班，由专职门卫24小时全天值班。 '
        'H. 各楼配备清扫工，负责宿舍楼公用部位的卫生保洁工作。 '
        'I. 提供各楼的水、电、房屋、家具等设施的维修服务，紧急情况实行24小时服务制度。'
    ),
    'dorm-services': (
        '物业服务 空调租赁 水电缴费 鲜奶订购 园区指南 楼栋电话 网络申请'
    ),
    'wireless': (
        '服务名称：无线网络 服务对象： 学生、教职工、其他人员 办理方式：线上 受理时限：立即开通 '
        '服务介绍 网络信息中心提供如下无线网络信号，供全校师生及访客使用。 '
        '无线网络信号 服务对象 服务说明 SJTU 教职工 使用jAccount账号登录。 学生 '
        'SJTU-Guest 访客 由教职工为来访人员申请。 前往申请 eduroam '
        'eduroam 联盟成员单位的用户 请使用者咨询其所在单位IT。 '
        '使用须知： 请严格遵守国家和有关部门网络安全相关的法律、法规、制度，以及学校的相关规定使用无线网络。 '
        'SJTU和SJTU-Guest目前的覆盖范围仅限于校内及校区间通勤车。'
    ),
    'hospital-hours': (
        '闵行校区 地址：位于2号门附近、9号楼前、南区体育场 以南，校园巴士有校医院站点 '
        '电话：54742400 门诊时间：周一至周五（非节假日） 上午：8:30-16:45 '
        '值班时间：夜间：16:40-次日8:30，节假日24小时'
    ),
    'insurance-enrollment': (
        '我校2027年度大学生城乡居民基本医疗保险（以下简称“医保”）集中参保即日起开始受理，'
        '至2026年12月11日（校内集中受理时间）结束。在城乡居民医保集中参保期内缴纳基本医疗保险费'
        '且连续参保的人员，可享受2027年度（1月1日至12月31日）城乡居民医保待遇。'
    ),
    'insurance-fee': (
        '2027年度大学生“医保”总筹资标准调整为1645元/年，其中个人缴费400元/年、'
        '财政补助1245元/年，保障时间：2027年1月1日-2027年12月31日。'
    ),
    'insurance-visit': (
        '在本市就读的全日制参保大学生可自主选择到本市范围内的医保定点医疗机构就医。 '
        '门诊就医时持社会保障卡、门急诊就医记录册等医保就医凭证或扫医保电子凭证'
        '（也称“医保码”），按前述待遇标准直接支付个人应承担部分的费用。'
    ),
    'health-check': (
        '新生入学体检时间为入学后三周内，由校内医疗机构与教务处、研究生院安排。'
    ),
}


def source_record(spec, content, stamp):
    digest = sha256(content)
    return {
        'id': spec['id'],
        'title': spec['title'],
        'publisher': spec['publisher'],
        'url': spec['url'],
        'check_url': spec['url'],
        'source_type': 'official',
        'published_at': spec['published_at'],
        'fetched_at': stamp,
        'public_access': True,
        'snapshot_path': f"evidence/{spec['filename']}",
        'content_hash': digest,
        'format': spec.get('format', 'html'),
        'wiki_path': None,
        'wiki_commit': None,
        'access_status': 'ok',
        'extraction_status': 'ok',
        'comparison': spec['comparison'],
        'comparison_hash': sha256(comparison_content(content, spec['comparison'])),
        'attribution': spec['publisher'],
    }


def entry(identifier, topic, title, body, source_id, quote_key, roles, keywords, limitation,
          year=None, validity=None):
    source = next(item for item in SOURCE_RECORDS if item['id'] == source_id)
    default_validity = (
        {'from': '2026-07-22', 'until': '2026-12-31', 'certainty': 'bounded'}
        if topic == 'arrival'
        else {'from': None, 'until': '2026-12-31', 'certainty': 'bounded'}
        if topic == 'library'
        else {'from': None, 'until': None, 'certainty': 'unknown'}
    )
    return {
        'id': identifier,
        'topic': topic,
        'title': title,
        'body': body,
        'kind': 'official_rule',
        'scope': {
            'campuses': ['minhang'],
            'populations': (['domestic_undergraduate_new'] if topic in ('arrival', 'campus_life', 'health')
                            else ['undergraduate']),
            'academic_years': [year] if year else [],
            'colleges': ['all'],
        },
        'validity': validity or default_validity,
        'evidence': [{
            'source_id': source_id,
            'content_hash': source['content_hash'],
            'quote': QUOTES[quote_key],
            'locator': source['title'],
        }],
        'verification': {
            'status': 'verified',
            'checked_at': STAMP,
            'method': 'official_public_page_exact_quote_review',
            'human_reviewed': False,
            'note': '公开官网页面已抓取并逐字核对；由构建脚本校验，未声称学校人工审核。',
        },
        'supersedes': [],
        'conflicts': [],
        'roles': roles,
        'keywords': keywords,
        'limitations': limitation,
    }


def fetch(spec):
    request = Request(spec['url'], headers={'User-Agent': 'SJTU-Campus-Walk-Knowledge/1.0'})
    with urlopen(request, timeout=30) as response:
        content = response.read(4_000_001)
    if len(content) > 4_000_000:
        raise ValueError(f"Source too large: {spec['url']}")
    return content


def build(download):
    global SOURCE_RECORDS, STAMP
    STAMP = datetime.now(timezone.utc).isoformat()
    SOURCE_RECORDS = []
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    for spec in SOURCES:
        path = EVIDENCE / spec['filename']
        # Hashes cover the exact downloaded bytes; never normalize line endings.
        if spec.get('local'):
            if not path.is_file():
                raise ValueError(f"Local evidence missing: {path}")
            content = path.read_bytes()
        elif download or not path.is_file():
            content = fetch(spec)
            path.write_bytes(content)
        else:
            content = path.read_bytes()
        SOURCE_RECORDS.append(source_record(spec, content, STAMP))

    common = {
        'verification': '2026年官方迎新网页面；仅适用于闵行校区国内本科新生。',
    }
    entries = [
        entry('arrival-2026-registration', 'arrival', '2026级本科新生报到注册时间与方式',
              '2026级本科新生报到注册时间为2026年8月25日8:00至16:00。'
              '新生需到闵行校区各入住住宿楼栋及录取学院扫码、刷脸报到注册，并携带录取通知书和身份证。',
              'official-welcome-2026-registration', 'arrival-registration',
              ['gate_guard', 'senior_guide'], ['报到', '注册', '时间', '地点', '录取通知书', '身份证'],
              common['verification'] + '具体安排若调整，以迎新网最新通知为准。', '2026'),
        entry('arrival-2026-jaccount', 'arrival', '报到前完成jAccount和交我办入学清单',
              '新生应在来校前完成jAccount注册，并登录“交我办App”的新生入学清单，'
              '完成思源码领取、信息采集、宿舍需求调研、学费缴纳和健康状态调研等事项。',
              'official-welcome-2026-registration', 'arrival-jaccount',
              ['gate_guard', 'senior_guide'], ['jAccount', '交我办', '入学清单', '思源码', '学费'],
              common['verification'] + '不同年份的清单可能变化。', '2026'),
        entry('arrival-2026-green-channel', 'arrival', '家庭经济困难新生绿色通道',
              '难以在报到前完成学费缴纳的新生可通过绿色通道办理暂缓缴费入学，'
              '暂缓缴费额度最高为2万元；申请国家助学贷款的新生也需申请绿色通道。',
              'official-welcome-2026-registration', 'arrival-green-channel',
              ['gate_guard', 'senior_guide'], ['绿色通道', '学费', '助学贷款', '困难', '缴费'],
              common['verification'] + '额度与办理条件以学校最新审核通知为准。', '2026'),
        entry('arrival-2026-dorm-key', 'housing', '新生宿舍钥匙与生活代办用品领取',
              '先期订购的生活代办用品会放入宿舍橱柜。新生应在宿舍管理员处领取钥匙，'
              '清点代办用品，有缺少时及时联系宿舍管理员。',
              'official-welcome-2026-registration', 'arrival-dorm-key',
              ['roommate', 'gate_guard'], ['宿舍钥匙', '生活用品', '代办用品', '橱柜', '报到'],
              common['verification'] + '具体发放以入住楼栋现场安排为准。', '2026'),
        entry('arrival-2026-english-test', 'arrival', '新生英语水平测试',
              '学校会在新生进校后组织英语水平测试，具体时间和考场安排需关注入校后的通知。',
              'official-welcome-2026-registration', 'arrival-english-test',
              ['senior_guide'], ['英语', '水平测试', '新生', '考试', '考场'],
              common['verification'] + '本条不提供具体考试日期。', '2026'),
        entry('arrival-2026-records', 'arrival', '户口与党团组织关系材料',
              '户口迁移手续和党团组织关系在开学后办理。办理前应妥善保存户口迁移证、'
              '党团员档案等重要材料。',
              'official-welcome-2026-registration', 'arrival-records',
              ['gate_guard', 'senior_guide'], ['户口迁移', '党团', '档案', '材料'],
              common['verification'] + '具体办理窗口以开学后通知为准。', '2026'),
        entry('arrival-2026-campus-card', 'arrival', '校园卡与思源码用途',
              '校园卡和思源码可用于校园身份认证与支付。思源码可在交我办申领并开通支付，'
              '校园卡按学院通知领取。',
              'official-welcome-2026-registration', 'arrival-campus-card',
              ['gate_guard', 'senior_guide'], ['校园卡', '思源码', '身份认证', '支付', '领取'],
              common['verification'] + '卡片功能与领取方式可能调整。', '2026'),
        entry('arrival-2026-bank-card', 'arrival', '新生银行卡办理安排',
              '报到日至9月13日，新生可携有效身份证件到闵行校区学生中心办理学校合作的联名借记卡；'
              '奖助学金和补贴等将通过该银行卡发放。',
              'official-welcome-2026-registration', 'arrival-bank-card',
              ['gate_guard', 'senior_guide'], ['银行卡', '学生中心', '奖助学金', '身份证', '办理'],
              common['verification'] + '现场办理时间以银行和学校当年通知为准。', '2026'),
        entry('arrival-2026-help', 'arrival', '报到疑问咨询地点',
              '报到过程中遇到疑问，可向所属院系教务办公室或行政楼B112教务处注册与学务中心咨询。',
              'official-welcome-2026-registration', 'arrival-help',
              ['gate_guard', 'senior_guide'], ['咨询', '报到', '教务处', '院系', '行政楼'],
              common['verification'] + '办公安排可能变化，出发前请核对最新通知。', '2026'),
        entry('library-2026-hours', 'library', '图书馆开放时间',
              '上海交通大学图书馆新生指南列出的开放时间为周一至周日8:00至22:30。'
              '节假日或特殊情况会另行通知。',
              'official-library-fresh-2026', 'library-hours',
              ['library_assistant'], ['开放时间', '几点', '开馆', '闭馆', '关门'],
              '图书馆2026新生专栏；节假日和临时安排以图书馆最新通知为准。', '2026'),
        entry('library-2026-loan', 'library', '计划内学生外借周期与续借次数规则',
              '图书馆新生指南中的计划内学生规则为：借阅册数无限、外借周期30天、'
              '续借次数无限、每次续借周期30天、预约册数无限。',
              'official-library-fresh-2026', 'library-loan-table',
              ['library_assistant'], ['外借周期', '借多久', '续借', '借阅册数', '30天', '计划内学生'],
              '依据2026新生专栏表格；特殊馆藏、逾期或催还等条件和实际到期日需另行核对。', '2026'),
        entry('library-2026-reservation', 'library', '图书预约与取书',
              '预约图书可在各分馆取书，但医学院分馆和院系分馆除外；处理时间通常为2至3个工作日，'
              '预约图书在预约架保留1周，已外借图书在寒暑假暂停预约。',
              'official-library-fresh-2026', 'library-reservation',
              ['library_assistant'], ['预约', '取书', '保留一周', '假期', '分馆'],
              '依据2026新生专栏；实际取书地点和到书时间以系统通知为准。', '2026'),
        entry('library-2026-locations', 'library', '主馆和包玉刚馆馆藏侧重',
              '主馆是理工、生医、农、政法综合馆，数学和计算机类书籍可优先查找；'
              '包玉刚馆偏人文社科综合藏书，文学和英语类书籍可优先查找。',
              'official-library-fresh-2026', 'library-locations',
              ['library_assistant'], ['馆藏', '主馆', '包玉刚馆', '数学', '计算机', '文学', '英语'],
              '馆藏分布可能调整；索书号和实时馆藏状态以图书馆检索系统为准。', '2026'),
        entry('library-2026-contact', 'library', '图书馆问题咨询方式',
              '图书馆提供线上“交我办你问我答”和咨询专栏，也可现场咨询总服务台；'
              '总服务台电话为34206188，馆办公室电话为34206428。',
              'official-library-fresh-2026', 'library-contact',
              ['library_assistant'], ['咨询', '总服务台', '电话', '问题', '联系方式'],
              '依据2026新生专栏；联系方式和服务时间可能变化。', '2026'),
        entry('library-2026-resources', 'library', '思源探索资源检索范围',
              '思源探索（OurExplore）是一站式资源发现和获取平台，可检索馆藏中外文纸质资源、'
              '中文电子资源和外文电子资源。',
              'official-library-fresh-2026', 'library-resources',
              ['library_assistant'], ['思源探索', '资源检索', '电子资源', '数据库', '馆藏'],
              '检索范围以图书馆系统实际显示为准。', '2026'),
        entry('campus-card-2026-lost', 'campus_life', '校园卡挂失与解挂方式',
              '校园卡丢失后，可通过“交我办”PC版的信息服务-校园卡-校园卡查询、挂失，'
              '或“交我办”App的信息服务-我的校园卡办理挂失解挂；也可在指定校园卡自助机或餐厅圈存机挂失。',
              'official-campus-card-lost', 'campus-card-lost',
              ['senior_guide', 'gate_guard'], ['校园卡', '丢卡', '挂失', '解挂', '交我办', '圈存机'],
              '依据网络信息中心2025年更新页面；具体自助设备位置以现场和官网为准。'),
        entry('campus-card-2026-replace', 'campus_life', '校园卡补办方式',
              '校园卡遗失后应先挂失。推荐在“交我办”App的信息服务-校园卡-自助办卡申请，'
              '凭六位预约码到自助机取卡；也可在自助机选择自助办卡-补办卡，按设备要求核验身份后办理。',
              'official-campus-card-replace', 'campus-card-replace',
              ['senior_guide', 'gate_guard'], ['校园卡', '补办', '补卡', '自助办卡', '预约码', '自助机'],
              '依据网络信息中心2026年4月更新页面；取卡点与流程可能调整。'),
        entry('campus-card-2026-recharge', 'campus_life', '校园卡充值方式',
              '校园卡可通过“交我办”App充值、支付宝“校园一卡通”充值或校内现金充值点充值。'
              '线上充值后到食堂实体卡机具刷卡同步余额；每天23:00至次日5:00不要充值。',
              'official-campus-card-recharge', 'campus-card-recharge',
              ['senior_guide', 'gate_guard'], ['校园卡', '充值', '余额', '支付宝', '交我办', '现金'],
              '依据网络信息中心2024年12月更新页面；充值点和服务时间可能变化。'),
        entry('hospital-2026-hours', 'health', '闵行校区校医院位置与门诊时间',
              '校医院闵行院区位于2号门附近、9号楼前、南区体育场以南，电话54742400。'
              '非节假日周一至周五上午8:30至16:45门诊；夜间16:40至次日8:30及节假日24小时值班。',
              'official-hospital-home', 'hospital-hours',
              ['senior_guide', 'gate_guard'], ['校医院', '闵行', '门诊', '时间', '地址', '夜间'],
              '校医院官网公开信息；节假日门诊安排以医院最新通知为准。'),
        entry('health-insurance-2027-enrollment', 'health', '2027年度大学生医保集中参保时间',
              '2027年度大学生医保集中参保已开始，校内集中受理截止到2026年12月11日。'
              '在集中参保期内缴费且连续参保，可享受2027年全年居民医保待遇。',
              'official-hospital-insurance-2027', 'insurance-enrollment',
              ['senior_guide', 'gate_guard'], ['医保', '参保', '缴费', '2027', '截止时间', '新生'],
              '依据校医院2026年11月27日通知；如学校发布补充通知，以最新通知为准。',
              validity={'from': '2026-11-27', 'until': '2027-12-31', 'certainty': 'bounded'}),
        entry('health-insurance-2027-fee', 'health', '2027年度大学生医保个人缴费标准',
              '2027年度大学生医保个人缴费为400元/年，财政补助1245元/年，'
              '保障时间为2027年1月1日至12月31日。',
              'official-hospital-insurance-2027', 'insurance-fee',
              ['senior_guide', 'gate_guard'], ['医保', '费用', '缴费', '400元', '保障时间'],
              '依据校医院2027年度参保通知；家庭经济困难学生资助和特殊身份政策另见通知。',
              validity={'from': '2026-11-27', 'until': '2027-12-31', 'certainty': 'bounded'}),
        entry('health-insurance-2026-visit', 'health', '大学生医保就医结算方式',
              '在本市就读的全日制参保大学生可选择本市医保定点医疗机构就医。'
              '门诊时出示社会保障卡、门急诊就医记录册或医保电子凭证，按医保待遇直接支付个人承担部分。',
              'official-hospital-settlement-2026', 'insurance-visit',
              ['senior_guide', 'gate_guard'], ['医保', '看病', '就医', '报销', '医保码', '社保卡'],
              '依据2026年11月大学生医保就医结算说明；具体报销比例和定点机构以医保系统为准。',
              validity={'from': '2026-11-25', 'until': '2026-12-31', 'certainty': 'bounded'}),
        entry('health-2026-freshman-exam', 'health', '新生入学体检时间',
              '新生入学体检安排在入学后三周内，由校内医疗机构与教务处、研究生院安排。',
              'official-hospital-rules-2026', 'health-check',
              ['senior_guide', 'gate_guard'], ['新生', '体检', '入学体检', '健康档案'],
              '依据2026年版学生健康管理及医疗保障细则；具体日期以院系和校医院通知为准。',
              validity={'from': '2026-11-25', 'until': '2026-12-31', 'certainty': 'bounded'}),
        entry('housing-2026-door-security', 'housing', '宿舍楼门卫与门禁服务',
              '学生宿舍各楼设有门卫值班，由专职门卫24小时全天值班。宿舍楼栋门禁也使用校园卡。',
              'official-ourhome-dorm-info', 'dorm-facilities',
              ['roommate', 'senior_guide'], ['宿舍', '门禁', '门卫', '刷卡', '24小时'],
              '依据家园网楼栋介绍；具体门禁开放规则以所住楼栋通知为准。'),
        entry('housing-2026-network', 'housing', '宿舍网络与校园无线网',
              '每间学生宿舍房间均开通有线和无线网络。校园SJTU无线网由学生使用jAccount账号登录，'
              '覆盖校内及校区间通勤车。',
              'official-ourhome-dorm-info', 'dorm-facilities',
              ['roommate', 'senior_guide'], ['宿舍', '网络', '无线网', '有线网', 'jAccount', 'SJTU'],
              '网络服务要求以网络信息中心最新说明为准；其他来源的同名Wi-Fi不要输入jAccount。'),
        entry('housing-2026-repair', 'housing', '宿舍水电房屋与家具维修',
              '学校提供宿舍水、电、房屋和家具等设施的维修服务，紧急情况实行24小时服务制度。'
              '网络信息中心官网提供“自助报修”入口。',
              'official-ourhome-dorm-info', 'dorm-facilities',
              ['roommate', 'senior_guide'], ['宿舍', '维修', '报修', '水电', '家具', '24小时'],
              '依据家园网楼栋介绍；报修入口和响应安排以学校当前系统为准。'),
        entry('housing-2026-utility-payment', 'housing', '宿舍水电缴费与网络申请入口',
              '上海交大家园网提供“水电缴费”和“网络申请”入口，分别连接到学校的缴费与网络服务系统。',
              'official-ourhome-home', 'dorm-services',
              ['roommate', 'senior_guide'], ['宿舍', '水电', '缴费', '网络申请', '网络'],
              '依据家园网公开服务入口；登录和办理要求由对应业务系统决定。'),
        entry('housing-2026-wireless-network', 'housing', '校园SJTU无线网使用方式',
              '上海交大校园无线网络服务对象包括学生，办理方式为线上且写明立即开通。'
              '学生使用jAccount账号登录SJTU无线网。',
              'official-network-wireless', 'wireless',
              ['roommate', 'senior_guide'], ['宿舍', '无线网', '校园网', 'jAccount', 'SJTU', '网络'],
              '依据网络信息中心无线网服务页；设备和证书操作以最新说明为准。'),
    ]
    for item in entries:
        source = next(s for s in SOURCE_RECORDS if s['id'] == item['evidence'][0]['source_id'])
        text = plain_text((EVIDENCE / Path(source['snapshot_path']).name).read_bytes(), 'html')
        compact_quote = ''.join(item['evidence'][0]['quote'].split())
        if compact_quote not in ''.join(text.split()):
            raise ValueError(f"Quote not found in official source: {item['id']}")

    (DATA / 'sources.json').write_text(json.dumps(SOURCE_RECORDS, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (DATA / 'entries.json').write_text(json.dumps(entries, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return SOURCE_RECORDS, entries


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    sources_built, entries_built = build(args.download)
    print(json.dumps({'sources': len(sources_built), 'entries': len(entries_built)}, ensure_ascii=False))
