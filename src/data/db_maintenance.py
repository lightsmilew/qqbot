#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据库维护脚本
用于清理旧数据、备份数据库、统计信息等操作

支持两种使用方式：
1. 交互式菜单（直接运行脚本）
2. 命令行参数（便于定时任务/自动化运维），例如：
   - python src/data/db_maintenance.py stats
   - python src/data/db_maintenance.py backup --db-path qqbot_sessions.db
   - python src/data/db_maintenance.py cleanup-sessions --days 30
   - python src/data/db_maintenance.py cleanup-records --days 30
   - python src/data/db_maintenance.py export-user 123456
   - python src/data/db_maintenance.py vacuum --db-path qqbot_sessions.db
"""

import os
import shutil
import sys
import argparse
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timezone, timedelta
from database import DatabaseManager
from session_manager import SessionManager

# 定义东八区
CST = timezone(timedelta(hours=8))

def get_cst_now():
    """获取东八区当前时间"""
    return datetime.now(CST)

def backup_database(db_path: str = "qqbot_sessions.db"):
    """备份数据库"""
    if not os.path.exists(db_path):
        print("数据库文件不存在")
        return False
    
    backup_name = f"qqbot_sessions_backup_{get_cst_now().strftime('%Y%m%d_%H%M%S')}.db"
    shutil.copy2(db_path, backup_name)
    print(f"数据库已备份到: {backup_name}")
    return True

def cleanup_old_data(days: int = 30):
    """清理旧数据"""
    session_manager = SessionManager()
    session_manager.cleanup_old_data(days)
    print(f"已清理{days}天前的旧数据")

def show_database_stats():
    """显示数据库统计信息"""
    db = DatabaseManager()
    
    with db.get_connection() as conn:
        cursor = conn.cursor()
        
        # 用户统计
        cursor.execute("SELECT COUNT(*) FROM users")
        user_count = cursor.fetchone()[0]
        
        # 会话统计
        cursor.execute("SELECT COUNT(*) FROM sessions")
        session_count = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM sessions WHERE is_active = 1")
        active_session_count = cursor.fetchone()[0]
        
        # 消息统计
        cursor.execute("SELECT COUNT(*) FROM messages")
        message_count = cursor.fetchone()[0]

        # 黑名单
        cursor.execute("SELECT COUNT(*) FROM blacklist WHERE is_active = 1")
        blacklist_count = cursor.fetchone()[0]

        # 违禁词
        cursor.execute("SELECT COUNT(*) FROM banned_words WHERE is_active = 1")
        banned_words_count = cursor.fetchone()[0]

        # 违禁图片
        cursor.execute("SELECT COUNT(*) FROM banned_images WHERE is_active = 1")
        banned_images_count = cursor.fetchone()[0]

        # 管理员群聊
        cursor.execute("SELECT COUNT(*) FROM admin_groups WHERE is_active = 1")
        admin_groups_count = cursor.fetchone()[0]

        # 管理员用户
        cursor.execute("SELECT COUNT(*) FROM admin_users WHERE is_active = 1")
        admin_users_count = cursor.fetchone()[0]

        # 违规记录
        cursor.execute("SELECT COUNT(*) FROM violations")
        violations_count = cursor.fetchone()[0]

        # 撤回记录（违规类型recall）
        cursor.execute("SELECT COUNT(*) FROM violations WHERE violation_type = 'recall'")
        recalls_count = cursor.fetchone()[0]

        # 消息缓存
        cursor.execute("SELECT COUNT(*) FROM message_cache")
        cache_count = cursor.fetchone()[0]
        
        # 数据库大小
        db_size = os.path.getsize("qqbot_sessions.db") if os.path.exists("qqbot_sessions.db") else 0
        db_size_mb = db_size / (1024 * 1024)
        
        print("📊 数据库统计信息：")
        print(f"用户数量: {user_count}")
        print(f"总会话数: {session_count}")
        print(f"活跃会话: {active_session_count}")
        print(f"总消息数: {message_count}")
        print(f"黑名单(有效): {blacklist_count}")
        print(f"违禁词(有效): {banned_words_count}")
        print(f"违禁图片(有效): {banned_images_count}")
        print(f"管理员群聊: {admin_groups_count}")
        print(f"管理员用户: {admin_users_count}")
        print(f"违规记录: {violations_count} (撤回: {recalls_count})")
        print(f"消息缓存: {cache_count}")
        print(f"数据库大小: {db_size_mb:.2f} MB")

def export_user_data(user_id: str):
    """导出用户数据"""
    session_manager = SessionManager()
    
    # 获取用户会话
    sessions = session_manager.get_user_sessions(user_id, 100)
    
    if not sessions:
        print(f"用户 {user_id} 没有会话记录")
        return
    
    # 导出每个会话
    export_data = {
        'user_id': user_id,
        'export_time': get_cst_now().isoformat(),
        'sessions': []
    }
    
    for session in sessions:
        session_data = session_manager.export_session(session['session_id'])
        export_data['sessions'].append(session_data)
    
    # 保存到文件
    import json
    filename = f"user_{user_id}_export_{get_cst_now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(export_data, f, ensure_ascii=False, indent=2)
    
    print(f"用户数据已导出到: {filename}")

def vacuum_database(db_path: str = "qqbot_sessions.db"):
    """压缩数据库（VACUUM），回收碎片空间。"""
    try:
        if not os.path.exists(db_path):
            print("数据库文件不存在")
            return False
        db = DatabaseManager(db_path)
        with db.get_connection() as conn:
            conn.execute("VACUUM")
        print("已完成数据库VACUUM压缩")
        return True
    except Exception as e:
        print(f"VACUUM失败: {e}")
        return False

def cleanup_old_records(days: int = 30):
    """清理旧记录（消息缓存、违规记录），按创建时间阈值。
    注意：会话与消息清理仍使用 SessionManager.cleanup_old_data。"""
    threshold = get_cst_now() - timedelta(days=days)
    threshold_str = threshold.strftime('%Y-%m-%d %H:%M:%S')
    db = DatabaseManager()
    removed = { 'message_cache': 0, 'violations': 0 }
    with db.get_connection() as conn:
        cursor = conn.cursor()
        # 清理消息缓存
        cursor.execute("DELETE FROM message_cache WHERE created_at < ?", (threshold_str,))
        removed['message_cache'] = cursor.rowcount if cursor.rowcount is not None else 0
        # 清理较早的违规记录（不含近 days 天）
        cursor.execute("DELETE FROM violations WHERE created_at < ?", (threshold_str,))
        removed['violations'] = cursor.rowcount if cursor.rowcount is not None else 0
        conn.commit()
    print(f"已清理旧记录：message_cache={removed['message_cache']}, violations={removed['violations']}")

def cleanup_old_logs(days: int = 30, logs_dir: str = "logs"):
    """清理旧日志文件内容（删除指定天数之前的日志行，保留文件）
    
    解析日志文件中的日期，删除超过指定天数的日志行。
    日志格式: [2025-11-21 11:36:02] [INFO] [websocket] - 消息内容
    
    Args:
        days: 清理多少天之前的日志内容
        logs_dir: 日志目录路径（默认：logs）
    
    Returns:
        处理过的文件列表和删除的行数统计
    """
    import re
    
    # 获取项目根目录（src/data 的父目录的父目录）
    current_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(os.path.dirname(current_dir))
    logs_path = os.path.join(project_root, logs_dir)
    
    if not os.path.exists(logs_path):
        print(f"日志目录不存在: {logs_path}")
        return {}
    
    # 计算时间阈值
    threshold_time = get_cst_now() - timedelta(days=days)
    threshold_date_str = threshold_time.strftime('%Y-%m-%d')
    
    # 要清理的日志文件模式
    log_patterns = ['all.log', 'error.log']
    processed_files = {}
    
    # 日志日期格式正则: [2025-11-21 11:36:02]
    date_pattern = re.compile(r'^\[(\d{4}-\d{2}-\d{2})\s+\d{2}:\d{2}:\d{2}\]')
    
    # 遍历日志目录
    for filename in os.listdir(logs_path):
        file_path = os.path.join(logs_path, filename)
        
        # 只处理文件，跳过目录
        if not os.path.isfile(file_path):
            continue
        
        # 检查是否匹配日志文件模式（包括轮转文件，如 all.log.1, error.log.2）
        is_log_file = False
        for pattern in log_patterns:
            if filename == pattern or filename.startswith(pattern + '.'):
                is_log_file = True
                break
        
        if not is_log_file:
            continue
        
        try:
            # 读取文件内容
            with open(file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            if not lines:
                continue
            
            # 过滤出需要保留的行（日期在阈值之后的）
            kept_lines = []
            removed_count = 0
            
            for line in lines:
                line = line.rstrip('\n\r')
                if not line.strip():
                    # 保留空行
                    kept_lines.append(line)
                    continue
                
                # 尝试提取日期
                match = date_pattern.match(line)
                if match:
                    log_date_str = match.group(1)
                    # 比较日期字符串（格式：YYYY-MM-DD）
                    if log_date_str >= threshold_date_str:
                        kept_lines.append(line)
                    else:
                        removed_count += 1
                else:
                    # 无法解析日期的行，可能是多行日志的后续行，保留
                    # 或者检查上一行是否被保留
                    if kept_lines:
                        kept_lines.append(line)
                    else:
                        # 如果第一行就无法解析日期，可能是文件格式问题，保留该行
                        kept_lines.append(line)
            
            # 如果有删除的行，写回文件
            if removed_count > 0:
                with open(file_path, 'w', encoding='utf-8') as f:
                    for line in kept_lines:
                        f.write(line + '\n')
                
                processed_files[filename] = {
                    'removed_lines': removed_count,
                    'kept_lines': len(kept_lines)
                }
                print(f"✅ {filename}: 删除了 {removed_count} 行，保留了 {len(kept_lines)} 行")
            else:
                print(f"📋 {filename}: 没有需要清理的内容（所有日志都在 {days} 天内）")
                
        except Exception as e:
            print(f"❌ 处理日志文件失败 {filename}: {e}")
    
    if processed_files:
        total_removed = sum(info['removed_lines'] for info in processed_files.values())
        print(f"\n✅ 清理完成：共处理 {len(processed_files)} 个文件，删除 {total_removed} 行日志")
    else:
        print(f"\n📋 没有需要清理的日志内容（{days}天之前）")
    
    return processed_files


def build_arg_parser() -> argparse.ArgumentParser:
    """构建命令行参数解析器"""
    parser = argparse.ArgumentParser(
        description="QQ 机器人数据库维护工具（支持交互式与命令行两种模式）"
    )
    subparsers = parser.add_subparsers(dest="command", help="可用子命令")

    # 1. 统计信息
    subparsers.add_parser("stats", help="显示数据库统计信息")

    # 2. 备份数据库
    backup_parser = subparsers.add_parser("backup", help="备份数据库文件")
    backup_parser.add_argument(
        "--db-path",
        default="qqbot_sessions.db",
        help="数据库路径（默认：qqbot_sessions.db）",
    )

    # 3. 清理旧会话数据（会话/消息）
    cleanup_sessions_parser = subparsers.add_parser(
        "cleanup-sessions", help="清理旧会话数据（会话/消息）"
    )
    cleanup_sessions_parser.add_argument(
        "--days",
        type=int,
        default=30,
        help="清理多少天之前的数据（默认：30）",
    )

    # 4. 清理旧记录（违规/消息缓存）
    cleanup_records_parser = subparsers.add_parser(
        "cleanup-records", help="清理旧记录（违规/消息缓存）"
    )
    cleanup_records_parser.add_argument(
        "--days",
        type=int,
        default=30,
        help="清理多少天之前的数据（默认：30）",
    )

    # 5. 清理旧日志文件
    cleanup_logs_parser = subparsers.add_parser(
        "cleanup-logs", help="清理旧日志文件（all.log 和 error.log 及其轮转文件）"
    )
    cleanup_logs_parser.add_argument(
        "--days",
        type=int,
        default=30,
        help="清理多少天之前的日志文件（默认：30）",
    )
    cleanup_logs_parser.add_argument(
        "--logs-dir",
        default="logs",
        help="日志目录路径（默认：logs）",
    )

    # 6. 导出用户数据
    export_parser = subparsers.add_parser("export-user", help="导出指定用户的会话数据")
    export_parser.add_argument(
        "user_id",
        help="用户 ID",
    )

    # 6. VACUUM 压缩数据库
    vacuum_parser = subparsers.add_parser("vacuum", help="压缩数据库（VACUUM）")
    vacuum_parser.add_argument(
        "--db-path",
        default="qqbot_sessions.db",
        help="数据库路径（默认：qqbot_sessions.db）",
    )

    return parser


def run_cli_mode():
    """命令行模式入口（用于自动化/定时任务）"""
    parser = build_arg_parser()
    args = parser.parse_args()

    if not args.command:
        # 未提供子命令，打印帮助
        parser.print_help()
        return

    if args.command == "stats":
        show_database_stats()
    elif args.command == "backup":
        backup_database(db_path=args.db_path)
    elif args.command == "cleanup-sessions":
        cleanup_old_data(days=args.days)
    elif args.command == "cleanup-records":
        cleanup_old_records(days=args.days)
    elif args.command == "cleanup-logs":
        cleanup_old_logs(days=args.days, logs_dir=args.logs_dir)
    elif args.command == "export-user":
        export_user_data(args.user_id)
    elif args.command == "vacuum":
        vacuum_database(db_path=args.db_path)
    else:
        parser.print_help()


def run_interactive_mode():
    """交互式菜单模式"""
    print("🐱 QQ机器人数据库维护工具")
    print("1. 显示数据库统计")
    print("2. 备份数据库")
    print("3. 清理旧会话数据（会话/消息）")
    print("4. 清理旧记录（违规/消息缓存）")
    print("5. 清理旧日志文件（all.log/error.log）")
    print("6. 导出用户数据")
    print("7. 数据库压缩（VACUUM）")
    print("8. 退出")

    while True:
        try:
            choice = input("\n请选择操作 (1-8): ").strip()

            if choice == "1":
                show_database_stats()
            elif choice == "2":
                backup_database()
            elif choice == "3":
                days = input("请输入清理天数 (默认30天): ").strip()
                days = int(days) if days.isdigit() else 30
                cleanup_old_data(days)
            elif choice == "4":
                days = input("请输入清理天数 (默认30天): ").strip()
                days = int(days) if days.isdigit() else 30
                cleanup_old_records(days)
            elif choice == "5":
                days = input("请输入清理天数 (默认30天): ").strip()
                days = int(days) if days.isdigit() else 30
                cleanup_old_logs(days)
            elif choice == "6":
                user_id = input("请输入用户ID: ").strip()
                if user_id:
                    export_user_data(user_id)
            elif choice == "7":
                vacuum_database()
            elif choice == "8":
                print("再见喵~")
                break
            else:
                print("无效选择，请重新输入")

        except KeyboardInterrupt:
            print("\n\n再见喵~")
            break
        except Exception as e:
            print(f"操作失败: {e}")


def main():
    """主函数：优先使用命令行模式，未提供参数时回退到交互式菜单"""
    if len(sys.argv) > 1:
        # 有参数时走命令行模式
        run_cli_mode()
    else:
        # 无参数时进入交互式菜单
        run_interactive_mode()

if __name__ == "__main__":
    main()
