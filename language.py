"""The language of the app. English texts are the keys, so a missing translation shows English."""
import ctypes

from settings import load_settings

NAMES = {"en": "English", "zh": "简体中文"}
CHINESE = {
    # Main window
    "Ready for MP4 or MOV. You can also drop the video here.": "请选择 MP4 或 MOV 视频，也可以直接拖到这里。",
    "Ready for MP4 or MOV": "请选择 MP4 或 MOV 视频",
    "Cuts a badminton video into one clip per rally.": "把羽毛球视频按回合剪成一个个片段。",
    "Clip name": "片段名称",
    "Game scores (optional)": "各局比分（可选）",
    "For example 21-18, 19-21. Leave blank for partial footage.": "例如 21-18, 19-21。不是完整比赛时请留空。",
    "Saved as {0}.mp4, {1}.mp4 ...": "保存为 {0}.mp4、{1}.mp4……",
    "Save clips to": "保存位置",
    "Beside the video": "视频所在文件夹",
    "Change...": "更改…",
    "A new folder beside the video": "在视频旁边新建文件夹",
    "Review before export": "导出前检查",
    "Play, select, correct and name the rallies.": "播放、选择、修正和命名回合。",
    "Mark my court": "标出我的场地",
    "For videos that also show other courts.": "适用于画面里还有其他场地的视频。",
    "Manual mode": "手动模式",
    "No search. You mark every rally yourself while you watch the video.": "不自动查找。你边看视频边自己标出每个回合。",
    "Keep original quality": "保持原画质",
    "Fast. Turn off to convert the clips to H.264.": "速度快。关闭后片段会转换为 H.264。",
    "Help improve the detection": "帮助改进识别",
    "You are asked whether to share your corrections.": "会询问你是否愿意分享你的修正。",
    "Delete shared corrections": "删除已分享的修正",
    "Choose video and split": "选择视频并剪辑",
    "Open clips folder": "打开片段文件夹",
    "Check for updates": "检查更新",
    "Update to {0}": "更新到 {0}",
    "Version {0}": "版本 {0}",
    "Cancel": "取消",
    "Stopping...": "正在停止…",
    "Videos": "视频",
    "All files": "所有文件",
    "Drop one MP4 or MOV video.": "请只拖入一个 MP4 或 MOV 视频。",
    "Game scores": "各局比分",
    "Review": "检查",
    "Review rally boundaries": "请检查各回合的起止时间",
    "Could not finish processing": "处理未完成",
    "Stopped. Clips already saved: {0}. They stay in the folder.": "已停止。已保存的 {0} 个片段仍在文件夹中。",
    "Stopped. No clips were saved.": "已停止。没有保存任何片段。",
    "Your marks are kept. Choose the video again to continue.": "你的标记已保留。再次选择这个视频即可继续。",
    "You marked rallies in this video before: {0}.\n\nContinue with them? With No you start with an empty list.": "你以前在这个视频里标出过 {0} 个回合。\n\n要继续吗？选“否”则从空列表开始。",
    "Share your rallies?": "愿意分享你标出的回合吗？",
    "You marked the rallies by hand. The developer can use this to find rallies better.\n\nFor this the app has to measure the movement in the video now. That takes as long as the automatic search. Nothing is sent yet: afterwards you see what would be sent and decide.\n\nMeasure now?": "你手动标出了回合，开发者可以用这些信息改进识别。\n\n为此，软件现在需要分析视频里的运动，所需时间和自动查找一样长。现在不会发送任何内容：分析完后，你可以查看要发送的内容，再做决定。\n\n现在分析吗？",
    "Saved {0} clips": "已保存 {0} 个片段",
    "{0} points expected": "按比分应有 {0} 个回合",
    "{0} unsure parts left out, turn on the review to see them": "{0} 个不确定的片段未导出，开启“导出前检查”可查看",
    "No sustained movement detected.": "没有检测到持续的运动。",
    "Clips cannot be saved in\n{0}\n\nChoose another folder with the button beside \"Save clips to\".":
        "无法把片段保存到\n{0}\n\n请用“保存位置”旁边的按钮选择其他文件夹。",
    "Install version {0} now?\n\nRally Splitter closes and starts again. Your clips and settings are kept.":
        "现在安装版本 {0} 吗？\n\nRally Splitter 会关闭并重新启动，片段和设置都会保留。",
    "Downloading the new version": "正在下载新版本",
    "The update failed. {0}": "更新失败。{0}",
    "GitHub cannot be reached. Try again later.": "无法连接 GitHub，请稍后再试。",
    "Version {0} is the newest version.": "版本 {0} 已是最新版本。",
    "The new version cannot be verified.": "无法验证新版本。",
    "The download is damaged. Please try again.": "下载的文件已损坏，请重试。",
    # Processing
    "Reading video details": "正在读取视频信息",
    "Watching the court": "正在分析场上的运动",
    "Watching the court without the graphics decoder, this takes longer": "正在分析场上的运动（没有使用显卡解码，需要更长时间）",
    "{0} of {1} min": "第 {0} 分钟，共 {1} 分钟",
    "about {0} min left": "大约还需 {0} 分钟",
    "about {0} s left": "大约还需 {0} 秒",
    "The video could not be read for two minutes. Copy it to this PC and try again.":
        "已经两分钟无法读取视频。请把视频复制到这台电脑后再试。",
    "The clips need about {0} GB, but only {1} GB are free.\n\nChoose another folder? "
    "With No, as many clips as fit are saved.":
        "片段大约需要 {0} GB，但只有 {1} GB 可用空间。\n\n要选择其他文件夹吗？选“否”则保存到空间用完为止。",
    "Listening for racket hits": "正在识别击球声",
    "Saving rally {0} of {1}": "正在保存第 {0} 个回合，共 {1} 个",
    "Complete": "完成",
    "FFmpeg is missing. Run RallySplitter-Setup.exe again with an internet connection.":
        "缺少 FFmpeg。请联网后重新运行 RallySplitter-Setup.exe。",
    "FFmpeg failed on {0}": "FFmpeg 无法处理 {0}",
    "Cannot read the video duration.": "无法读取视频时长。",
    "The marked court is too small.": "标出的场地太小。",
    "Select a longer recording.": "请选择更长的视频。",
    "No readable video frames.": "视频中没有可读取的画面。",
    "Too many existing output folders.": "已有的输出文件夹太多。",
    # Court window
    "Which court?": "哪个场地？",
    "Drag the yellow points to the corners of your court on the floor": "把黄点拖到你的场地在地面上的四个角",
    "Then pull the white points up until the box holds the players up to their heads. "
    "Only movement inside the box counts.":
        "然后向上拖动白点，直到方框包住球员的头部。只统计方框内的运动。",
    "Loading picture...": "正在加载画面…",
    "No picture of this video is available.": "无法显示这个视频的画面。",
    "Only one court: use whole picture": "只有一个场地：使用整个画面",
    "Follow this court": "分析这个场地",
    # Review window
    "Review rallies": "检查回合",
    "Green: the rally you are checking. Blue: exported. Without colour or grey: not exported.":
        "绿色：正在检查的回合。蓝色：导出。无颜色或灰色：不导出。",
    "File name": "文件名",
    "Serve": "发球",
    "End": "结束",
    "Length": "时长",
    "Clip names": "片段命名",
    "Name": "名称",
    "In the bar above, green is the rally you are checking, blue the other rallies and grey what is not exported. "
    "Click or drag there to move.":
        "上方的时间条中，绿色是正在检查的回合，蓝色是其他回合，灰色不导出。在时间条上点击或拖动可跳转。",
    "Previous rally": "上一个回合",
    "Next rally": "下一个回合",
    "Select": "勾选",
    "Deselect": "取消勾选",
    "Choose whether the current rally is exported.": "选择是否导出当前回合。",
    "Play": "播放",
    "Pause": "暂停",
    "not exported": "不导出",
    "not set": "未设置",
    "unsure": "不确定",
    "{0} rallies, {1} selected": "{0} 个回合，已选 {1} 个",
    "({0} points expected)": "（按比分应有 {0} 个）",
    "Saved as {0}.mp4": "保存为 {0}.mp4",
    "Saved as {0}.mp4 and so on": "保存为 {0}.mp4，依此类推",
    "Nothing selected": "未选择任何回合",
    "Export {0} clip": "导出 {0} 个片段",
    "Export {0} clips": "导出 {0} 个片段",
    "Go to a free position between two rallies to add one.": "请先移到两个回合之间的空白位置，再添加。",
    "Not possible at this position. Rallies stay in order and cannot overlap.":
        "这个位置不可以。回合必须按顺序排列，不能重叠。",
    "Select the rally for export first.": "请先勾选这个回合。",
    "Close without exporting? Your changes will be lost.": "不导出就关闭吗？所做的修改会丢失。",
    "Play rally": "播放回合",
    "\u2212 1 s": "\u2212 1 秒",
    "+ 1 s": "+ 1 秒",
    "Set serve": "设为发球",
    "Set end": "设为结束",
    "Split": "拆分",
    "Add rally": "添加回合",
    "Merge next": "与下一个合并",
    "Remove": "删除",
    "The rally starts at the current position. Between two rallies this moves the start of the next one. "
    "Key F sets the serve or the end, whichever is nearer.":
        "回合从当前位置开始。在两个回合之间时，会移动下一个回合的开始时间。F 键设置发球或结束，以较近的为准。",
    "The rally ends at the current position. Key F sets the serve or the end, whichever is nearer.":
        "回合在当前位置结束。F 键设置发球或结束，以较近的为准。",
    "The rally ends at the current position. Key F sets the serve and then the end.": "回合在当前位置结束。F 键先设置发球，再设置结束。",
    "A rally starts at the current position. At a free place this adds a new rally. Up to 5 seconds before a rally it "
    "moves the start of that rally. Key F sets the serve and then the end.":
        "回合从当前位置开始。在空白位置会添加新的回合。在某个回合之前 5 秒以内，则移动该回合的开始时间。F 键先设置发球，再设置结束。",
    "Mark rallies": "标出回合",
    "Play the video. Press Set serve when a rally starts and Set end when it is over.": "播放视频。回合开始时点“设为发球”，结束时点“设为结束”。",
    "Rallies without an end: {0}. Their clips are at most {1} seconds long. Export anyway?": "有 {0} 个回合没有设置结束时间，它们的片段最长 {1} 秒。仍然导出吗？",
    "Space play/pause   F serve, then end   W/S rally   A/D 1 s   Q undo   Backspace remove   1/2 = 1\u00d7/2\u00d7 speed":
        "空格 播放/暂停   F 先发球后结束   W/S 切换回合   A/D 1 秒   Q 撤销   退格 删除   1/2 = 1\u00d7/2\u00d7 倍速",
    "Cut the rally in two at the current position.": "在当前位置把回合分成两个。",
    "Add a rally that was missed. Go to its start, between two rallies. It gets 5 seconds, then use Set end.":
        "添加漏掉的回合。先移到它的开始处（在两个回合之间），新回合长 5 秒，再用“设为结束”调整。",
    "Join this rally and the next one.": "把这个回合和下一个合并。",
    "Take this rally off the list (key Backspace). Undo brings it back.": "从列表中删除这个回合（退格键），可用“撤销”恢复。",
    "Picture unavailable here. Move the position slightly.": "这里没有画面，请稍微移动位置。",
    "The player cannot show this video.": "播放器无法播放这个视频。",
    "Undo": "撤销",
    "Redo": "重做",
    "Select all": "全选",
    "Select none": "全不选",
    "Rename": "重命名",
    "{0} unsure part is not selected. Select it if it is a rally.": "{0} 个不确定的片段未选中。是回合的请勾选。",
    "{0} unsure parts are not selected. Select what is a rally.": "{0} 个不确定的片段未选中。是回合的请勾选。",
    "Space play/pause   F serve/end   W/S rally   A/D 1 s   Q undo   Backspace remove   1/2 = 1\u00d7/2\u00d7 speed":
        "空格 播放/暂停   F 发球/结束   W/S 切换回合   A/D 1 秒   Q 撤销   退格 删除   1/2 = 1\u00d7/2\u00d7 倍速",
    "Enter each game as 21-18 or 21-18, 19-21, 21-16.": "请按 21-18 或 21-18, 19-21, 21-16 的格式输入各局比分。",
    "Enter a completed score or leave it blank.": "请输入完整的比分，或者留空。",
    # Feedback
    "Share your corrections?": "愿意分享你的修正吗？",
    "You corrected the rallies: {0}. The developer can use this to find rallies better.":
        "你修正了回合：{0}。开发者可以用这些信息改进识别。",
    "{0} merged": "合并 {0} 个", "{0} split": "拆分 {0} 个", "{0} added": "添加 {0} 个", "{0} removed": "删除 {0} 个",
    "{0} with a new start or end": "调整起止时间 {0} 个", "{0} selected or deselected": "更改勾选 {0} 个",
    "Shared: how much moved on the court (5 numbers per second), the times of racket hits, the length of the "
    "video, whether a court was marked, the rallies found, your corrections, your answer below, the version of the app "
    "and a random number.":
        "会分享：场上运动量（每秒 5 个数值）、击球声的时间、视频时长、是否标出了场地、识别出的回合、你的修正、你在下面的回答、软件版本和一个随机编号。",
    "Not shared: the video, pictures, sound, names of files or clips, or anything about you.":
        "不会分享：视频、画面、声音、文件名、片段名称，以及任何关于你的信息。",
    "It is voluntary and used only to improve the app. It is stored for the developer at Cloudflare in the EU, "
    "for two years at most. You can delete it earlier in the main window.":
        "完全自愿，只用于改进本软件。数据为开发者保存在 Cloudflare 位于欧盟的服务器上，最多两年。你可以随时在主窗口中提前删除。",
    "I checked the whole video: every rally is selected, and nothing else.": "我检查了整个视频：所有回合都已勾选，其他片段都没有勾选。",
    "Do not ask again": "不再询问",
    "Send": "发送", "No, thanks": "不用了", "Show what is sent": "查看分享内容", "What is sent": "分享内容",
    "Save as a file": "保存为文件",
    "Sending...": "正在发送…",
    "Thank you. The data was sent.": "谢谢！数据已发送。",
    "You marked {0} rallies by hand. The developer can use this to find rallies better.": "你手动标出了 {0} 个回合。开发者可以用这些信息改进识别。",
    "Shared: how much moved on the court (5 numbers per second), the times of racket hits, the length of the video, whether a court was marked, the rallies that the app finds itself, the rallies you marked, your answer below, the version of the app and a random number.": "会分享：场上运动量（每秒 5 个数值）、击球声的时间、视频时长、是否标出了场地、软件自己识别出的回合、你标出的回合、你在下面的回答、软件版本和一个随机编号。",
    "Sending did not work. Try again, or save a file and give it to the person who gave you the app.":
        "发送失败。请重试，或者保存为文件，发给向你推荐本软件的人。",
    "The sent corrections were deleted.": "已分享的修正已删除。",
    "The sent corrections could not be deleted. Try again later.": "无法删除已分享的修正，请稍后再试。",
    "{0} min {1} s": "{0} 分 {1} 秒",
    "{0} s": "{0} 秒",
}
current = "en"


def use(code=None):
    """Switch to a language, or to the saved one. The first time it is the language of Windows."""
    global current
    code = code or load_settings().get("language")
    if code not in NAMES:
        try:
            code = "zh" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff == 4 else "en"
        except (AttributeError, OSError):
            code = "en"
    current = code


def tr(text, *values):
    """The text in the chosen language, with {0}, {1} ... filled in."""
    if current == "zh":
        text = CHINESE.get(text, text)
    return text.format(*values) if values else text


use()
