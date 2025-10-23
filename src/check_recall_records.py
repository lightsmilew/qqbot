#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
检查撤回记录数据库状态
"""

import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))

def check_recall_records():
    """检查撤回记录数据库状态"""
    print("🔍 检查撤回记录数据库状态...")
    
    print("\n1. 导入数据库管理器...")
    try:
        from data.database import DatabaseManager
        print("✅ 数据库管理器导入成功")
    except Exception as e:
        print(f"❌ 数据库管理器导入失败: {e}")
        return
    
    print("\n2. 创建数据库管理器实例...")
    try:
        db = DatabaseManager()
        print("✅ 数据库管理器实例创建成功")
    except Exception as e:
        print(f"❌ 数据库管理器实例创建失败: {e}")
        return
    
    print("\n3. 检查数据库表结构...")
    
    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            
            # 检查violations表结构
            cursor.execute("PRAGMA table_info(violations)")
            columns = cursor.fetchall()
            print("violations表结构:")
            for col in columns:
                print(f"  {col[1]} ({col[2]})")
            
            # 检查message_cache表结构
            cursor.execute("PRAGMA table_info(message_cache)")
            columns = cursor.fetchall()
            print("\nmessage_cache表结构:")
            for col in columns:
                print(f"  {col[1]} ({col[2]})")
                
    except Exception as e:
        print(f"❌ 检查表结构失败: {e}")
        return
    
    print("\n4. 检查violations表中的撤回记录...")
    
    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            
            # 查询所有撤回记录
            cursor.execute('''
                SELECT id, user_id, group_id, violation_type, content, matched_word, severity, created_at
                FROM violations 
                WHERE violation_type = 'recall'
                ORDER BY created_at DESC
            ''')
            recall_records = cursor.fetchall()
            
            print(f"找到 {len(recall_records)} 条撤回记录:")
            for record in recall_records:
                print(f"  ID: {record[0]}")
                print(f"  用户ID: {record[1]}")
                print(f"  群组ID: {record[2]}")
                print(f"  违规类型: {record[3]}")
                print(f"  内容: {record[4]}")
                print(f"  消息ID: {record[5]}")
                print(f"  严重程度: {record[6]}")
                print(f"  创建时间: {record[7]}")
                print("  ---")
                
    except Exception as e:
        print(f"❌ 查询撤回记录失败: {e}")
        return
    
    print("\n5. 检查message_cache表中的消息...")
    
    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            
            # 查询所有缓存消息
            cursor.execute('''
                SELECT message_id, user_id, group_id, content, created_at
                FROM message_cache 
                ORDER BY created_at DESC
                LIMIT 10
            ''')
            cached_messages = cursor.fetchall()
            
            print(f"找到 {len(cached_messages)} 条缓存消息:")
            for msg in cached_messages:
                print(f"  消息ID: {msg[0]}")
                print(f"  用户ID: {msg[1]}")
                print(f"  群组ID: {msg[2]}")
                print(f"  内容: {msg[3]}")
                print(f"  创建时间: {msg[4]}")
                print("  ---")
                
    except Exception as e:
        print(f"❌ 查询缓存消息失败: {e}")
        return
    
    print("\n6. 测试撤回记录查询方法...")
    
    # 测试get_recall_by_message_id方法
    try:
        # 如果有撤回记录，测试查询第一个
        if recall_records:
            test_message_id = recall_records[0][5]  # matched_word字段
            print(f"测试查询消息ID: {test_message_id}")
            
            recall_info = db.get_recall_by_message_id(test_message_id)
            if recall_info:
                print("✅ get_recall_by_message_id 查询成功:")
                print(f"  用户ID: {recall_info['user_id']}")
                print(f"  群组ID: {recall_info['group_id']}")
                print(f"  内容: {recall_info['content']}")
                print(f"  消息ID: {recall_info['message_id']}")
                print(f"  时间: {recall_info['created_at']}")
            else:
                print("❌ get_recall_by_message_id 查询失败")
        else:
            print("没有撤回记录可供测试")
    except Exception as e:
        print(f"❌ 测试撤回记录查询失败: {e}")
    
    print("\n7. 测试用户撤回记录查询...")
    
    try:
        # 测试get_all_recalls_by_user方法
        if recall_records:
            test_user_id = recall_records[0][1]  # user_id字段
            test_group_id = recall_records[0][2]  # group_id字段
            print(f"测试查询用户 {test_user_id} 在群组 {test_group_id} 的撤回记录")
            
            user_recalls = db.get_all_recalls_by_user(test_user_id, test_group_id, 10)
            print(f"找到 {len(user_recalls)} 条用户撤回记录:")
            for recall in user_recalls:
                print(f"  消息ID: {recall['message_id']}")
                print(f"  内容: {recall['content']}")
                print(f"  时间: {recall['created_at']}")
        else:
            print("没有撤回记录可供测试")
    except Exception as e:
        print(f"❌ 测试用户撤回记录查询失败: {e}")
    
    print("\n8. 添加测试撤回记录...")
    
    try:
        # 添加一条测试撤回记录
        test_data = {
            'user_id': '3208737779',
            'group_id': '701192278',
            'message_id': '1976496318',
            'content': '这是一条测试撤回消息内容',
            'severity': 'info'
        }
        
        with db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO violations 
                (user_id, group_id, violation_type, content, matched_word, severity, created_at)
                VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ''', (
                test_data['user_id'], 
                test_data['group_id'], 
                'recall', 
                test_data['content'], 
                test_data['message_id'], 
                test_data['severity']
            ))
            conn.commit()
            print("✅ 测试撤回记录添加成功")
            
            # 立即测试查询
            recall_info = db.get_recall_by_message_id(test_data['message_id'])
            if recall_info:
                print("✅ 新添加的撤回记录查询成功:")
                print(f"  消息ID: {recall_info['message_id']}")
                print(f"  内容: {recall_info['content']}")
            else:
                print("❌ 新添加的撤回记录查询失败")
                
    except Exception as e:
        print(f"❌ 添加测试撤回记录失败: {e}")
    
    print("\n9. 清理测试数据...")
    
    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                DELETE FROM violations 
                WHERE user_id = '3208737779' AND group_id = '701192278' AND violation_type = 'recall'
            ''')
            conn.commit()
            print("✅ 测试数据清理完成")
    except Exception as e:
        print(f"❌ 清理测试数据失败: {e}")
    
    print("\n✅ 撤回记录数据库状态检查完成！")

if __name__ == "__main__":
    check_recall_records()
