#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据库维护脚本
用于清理旧数据、备份数据库等操作
"""

import os
import shutil
import sys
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

def main():
    """主函数"""
    print("🐱 QQ机器人数据库维护工具")
    print("1. 显示数据库统计")
    print("2. 备份数据库")
    print("3. 清理旧会话数据（会话/消息）")
    print("4. 清理旧记录（违规/消息缓存）")
    print("5. 导出用户数据")
    print("6. 数据库压缩（VACUUM）")
    print("7. 退出")
    
    while True:
        try:
            choice = input("\n请选择操作 (1-7): ").strip()
            
            if choice == '1':
                show_database_stats()
            elif choice == '2':
                backup_database()
            elif choice == '3':
                days = input("请输入清理天数 (默认30天): ").strip()
                days = int(days) if days.isdigit() else 30
                cleanup_old_data(days)
            elif choice == '4':
                days = input("请输入清理天数 (默认30天): ").strip()
                days = int(days) if days.isdigit() else 30
                cleanup_old_records(days)
            elif choice == '5':
                user_id = input("请输入用户ID: ").strip()
                if user_id:
                    export_user_data(user_id)
            elif choice == '6':
                vacuum_database()
            elif choice == '7':
                print("再见喵~")
                break
            else:
                print("无效选择，请重新输入")
                
        except KeyboardInterrupt:
            print("\n\n再见喵~")
            break
        except Exception as e:
            print(f"操作失败: {e}")

if __name__ == "__main__":
    main()
