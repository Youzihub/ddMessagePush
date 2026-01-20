#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
调试重复记录问题
"""

import asyncio
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), '.'))

from database.mysql_client import mysql_client
from loguru import logger
import json

async def debug_duplicate_records():
    """调试重复记录"""
    
    try:
        # 连接数据库
        success = await mysql_client.connect()
        if not success:
            logger.error("数据库连接失败")
            return
        
        async with mysql_client.pool.acquire() as conn:
            async with conn.cursor() as cursor:
                # 获取最新时间
                latest_time_sql = """
                SELECT MAX(updated_at) as latest_time
                FROM arbitrage_opportunities
                """
                await cursor.execute(latest_time_sql)
                latest_time_result = await cursor.fetchone()
                latest_time = latest_time_result[0]
                
                logger.info(f"最新时间: {latest_time}")
                
                # 查看最新时间的所有记录，特别关注重复的
                sql = """
                SELECT 
                    id, symbols, exchanges, 
                    JSON_EXTRACT(details, '$.apr') as apr,
                    details, updated_at
                FROM arbitrage_opportunities 
                WHERE updated_at = %s
                ORDER BY JSON_EXTRACT(details, '$.apr') DESC
                """
                
                await cursor.execute(sql, (latest_time,))
                results = await cursor.fetchall()
                
                logger.info(f"最新时间共有 {len(results)} 条记录")
                logger.info("=" * 100)
                
                # 按交易对分组，查看重复情况
                symbol_groups = {}
                
                for row in results:
                    id_val, symbols, exchanges, apr, details, updated_at = row
                    
                    # 解析symbols
                    if isinstance(symbols, str):
                        symbol_list = json.loads(symbols)
                    else:
                        symbol_list = symbols
                    
                    symbol_key = symbol_list[0] if symbol_list else 'Unknown'
                    
                    if symbol_key not in symbol_groups:
                        symbol_groups[symbol_key] = []
                    
                    symbol_groups[symbol_key].append({
                        'id': id_val,
                        'symbols': symbols,
                        'exchanges': exchanges,
                        'apr': apr,
                        'exchanges_type': type(exchanges).__name__
                    })
                
                # 显示每个交易对的记录情况
                for symbol, records in symbol_groups.items():
                    if len(records) > 1:  # 只显示有重复的
                        logger.info(f"\n交易对: {symbol} (共{len(records)}条记录)")
                        logger.info("-" * 80)
                        
                        for i, record in enumerate(records, 1):
                            logger.info(f"  记录{i}:")
                            logger.info(f"    ID: {record['id']}")
                            logger.info(f"    symbols: {record['symbols']}")
                            logger.info(f"    exchanges: {record['exchanges']} (类型: {record['exchanges_type']})")
                            logger.info(f"    APR: {record['apr']}")
                            logger.info("")
                        
                        # 检查exchanges是否完全相同
                        exchanges_set = set()
                        for record in records:
                            exchanges_str = str(record['exchanges'])
                            exchanges_set.add(exchanges_str)
                        
                        logger.info(f"  不同的exchanges值: {len(exchanges_set)} 种")
                        for ex in exchanges_set:
                            logger.info(f"    - {ex}")
                        logger.info("=" * 80)
                
                # 测试当前的去重SQL
                logger.info("\n测试去重SQL:")
                dedup_sql = """
                SELECT 
                    id, symbols, exchanges,
                    JSON_EXTRACT(details, '$.apr') as apr
                FROM (
                    SELECT 
                        id, symbols, exchanges, details,
                        ROW_NUMBER() OVER (
                            PARTITION BY symbols, exchanges 
                            ORDER BY id DESC
                        ) as rn
                    FROM arbitrage_opportunities 
                    WHERE updated_at = %s
                ) ranked
                WHERE rn = 1
                ORDER BY JSON_EXTRACT(details, '$.apr') DESC
                LIMIT 10
                """
                
                await cursor.execute(dedup_sql, (latest_time,))
                dedup_results = await cursor.fetchall()
                
                logger.info(f"去重后记录数: {len(dedup_results)}")
                for i, row in enumerate(dedup_results, 1):
                    id_val, symbols, exchanges, apr = row
                    logger.info(f"  {i}. ID={id_val}, symbols={symbols}, exchanges={exchanges}, APR={apr}")
                
    except Exception as e:
        logger.error(f"调试出错: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        await mysql_client.close()

if __name__ == "__main__":
    asyncio.run(debug_duplicate_records())