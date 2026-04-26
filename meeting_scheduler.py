"""
ToT 会议安排工具
使用 Tree of Thoughts 方法解决会议室分配问题
"""

import copy
from typing import List, Dict, Tuple, Optional

# ============================================================
# 第一部分：定义数据结构
# ============================================================

class Meeting:
    """会议类"""
    def __init__(self, id: str, name: str, duration: int, attendees: int, time_slot: int = None):
        self.id = id              # 会议ID
        self.name = name          # 会议名称
        self.duration = duration  # 持续时间（小时）
        self.attendees = attendees # 参会人数
        self.time_slot = time_slot  # 分配的时间段（0-8代表9-17点）

class Room:
    """会议室类"""
    def __init__(self, id: str, name: str, capacity: int):
        self.id = id
        self.name = name
        self.capacity = capacity

class Schedule:
    """排班表类"""
    def __init__(self):
        self.assignments = []  # 每个元素: (会议, 房间, 时间段)
    
    def add(self, meeting: Meeting, room: Room, time_slot: int):
        self.assignments.append((meeting, room, time_slot))
    
    def copy(self):
        new = Schedule()
        new.assignments = self.assignments.copy()
        return new
    
    def is_conflict(self, meeting: Meeting, room: Room, time_slot: int) -> bool:
        """检查是否冲突"""
        for m, r, t in self.assignments:
            # 同一时间段不能在同一房间
            if r.id == room.id and t == time_slot:
                return True
            # 同一会议不能安排两次
            if m.id == meeting.id:
                return True
            # 同一时间段不能安排同一个人（这里简化：同一时间段不安排同一个会议）
        return False
    
    def get_score(self, meetings: List[Meeting], rooms: List[Room]) -> float:
        """评估当前排班表的分数"""
        if not self.assignments:
            return 0
        
        score = 0
        
        # 1. 已安排的会议数量（越高越好）
        score += len(self.assignments) * 10
        
        # 2. 房间利用率（参会人数/房间容量，越接近1越好）
        for meeting, room, _ in self.assignments:
            utilization = meeting.attendees / room.capacity
            if utilization <= 1:
                score += utilization * 5
            else:
                score -= (utilization - 1) * 10  # 人数超过容量，扣分
        
        # 3. 时间段分散程度（避免都挤在一起）
        time_slots_used = set([t for _, _, t in self.assignments])
        score += len(time_slots_used) * 2
        
        return score
    
    def get_unassigned_meetings(self, all_meetings: List[Meeting]) -> List[Meeting]:
        """获取未安排的会议"""
        assigned_ids = set([m.id for m, _, _ in self.assignments])
        return [m for m in all_meetings if m.id not in assigned_ids]

# ============================================================
# 第二部分：ToT 会议安排器
# ============================================================

class ToTMeetingScheduler:
    """
    Tree of Thoughts 会议安排器
    
    核心流程：
    1. 生成候选：每个未安排的会议，尝试所有（房间 x 时间段）组合
    2. 评估打分：计算每个候选的分数
    3. 选择：保留最好的 beam_width 个排班表
    4. 递归：继续安排下一个会议
    """
    
    def __init__(self, beam_width: int = 3, time_slots: List[int] = None):
        """
        参数:
            beam_width: 每步保留多少个最佳排班方案
            time_slots: 可用时间段（0-8 代表 9:00-17:00）
        """
        self.beam_width = beam_width
        self.time_slots = time_slots or list(range(9))  # 0=9:00, 1=10:00, ..., 8=17:00
        self.nodes_explored = 0
        self.best_schedule = None
        self.best_score = -float('inf')
    
    def time_slot_to_str(self, slot: int) -> str:
        """将时间段转换为可读字符串"""
        hour = 9 + slot
        return f"{hour}:00-{hour+1}:00"
    
    def generate_candidates(self, schedule: Schedule, meetings: List[Meeting], rooms: List[Room]) -> List[Tuple[Schedule, Meeting, Room, int]]:
        """
        生成候选排班方案
        返回: [(新排班表, 安排的会议, 房间, 时间段), ...]
        """
        candidates = []
        unassigned = schedule.get_unassigned_meetings(meetings)
        
        if not unassigned:
            return candidates
        
        # 只尝试下一个未安排的会议（按参会人数降序，大会议优先）
        next_meeting = sorted(unassigned, key=lambda m: -m.attendees)[0]
        
        # 尝试所有房间和时间段组合
        for room in rooms:
            for time_slot in self.time_slots:
                if not schedule.is_conflict(next_meeting, room, time_slot):
                    new_schedule = schedule.copy()
                    new_schedule.add(next_meeting, room, time_slot)
                    candidates.append((new_schedule, next_meeting, room, time_slot))
        
        return candidates
    
    def evaluate_schedule(self, schedule: Schedule, meetings: List[Meeting], rooms: List[Room]) -> float:
        """评估排班表质量"""
        return schedule.get_score(meetings, rooms)
    
    def solve(self, meetings: List[Meeting], rooms: List[Room], max_depth: int = None) -> Schedule:
        """
        ToT 主求解函数
        """
        self.nodes_explored += 1
        
        # 初始化
        if max_depth is None:
            max_depth = len(meetings)
        
        # BFS 队列：每个元素是 (排班表, 深度)
        queue = [(Schedule(), 0)]
        
        for depth in range(max_depth):
            if not queue:
                break
            
            # 生成当前层所有候选
            all_candidates = []
            for schedule, _ in queue:
                candidates = self.generate_candidates(schedule, meetings, rooms)
                all_candidates.extend(candidates)
            
            if not all_candidates:
                break
            
            # 评估每个候选
            evaluated = []
            for new_schedule, meeting, room, time_slot in all_candidates:
                score = self.evaluate_schedule(new_schedule, meetings, rooms)
                evaluated.append((score, new_schedule))
            
            # 去重（保留每个排班表的最高分）
            best_per_schedule = {}
            for score, schedule_obj in evaluated:
                key = id(schedule_obj)
                if key not in best_per_schedule or score > best_per_schedule[key][0]:
                    best_per_schedule[key] = (score, schedule_obj)
            
            # 按分数排序，保留最好的 beam_width 个
            sorted_schedules = sorted(best_per_schedule.values(), key=lambda x: -x[0])
            queue = [(sched, depth + 1) for score, sched in sorted_schedules[:self.beam_width]]
            
            # 更新最佳方案
            for score, sched in sorted_schedules[:self.beam_width]:
                if score > self.best_score:
                    self.best_score = score
                    self.best_schedule = sched
        
        return self.best_schedule
    
    def print_schedule(self, schedule: Schedule, meetings: List[Meeting], rooms: List[Room]):
        """打印排班结果"""
        if not schedule or not schedule.assignments:
            print("暂无排班方案")
            return
        
        print("\n" + "=" * 60)
        print("会议安排结果")
        print("=" * 60)
        
        # 按时间段排序
        sorted_assignments = sorted(schedule.assignments, key=lambda x: x[2])
        
        for meeting, room, time_slot in sorted_assignments:
            print(f"  {self.time_slot_to_str(time_slot)} | {meeting.name:10} | {room.name:8} | {meeting.attendees}人")
        
        print("-" * 60)
        
        # 统计信息
        unassigned = schedule.get_unassigned_meetings(meetings)
        if unassigned:
            print(f"\n⚠️ 未安排的会议:")
            for m in unassigned:
                print(f"   - {m.name} ({m.attendees}人, {m.duration}小时)")
        else:
            print(f"\n✅ 所有会议均已安排！")
        
        print(f"\n📊 安排会议数: {len(schedule.assignments)}/{len(meetings)}")
        print(f"📊 方案评分: {self.best_score:.2f}")

# ============================================================
# 第三部分：运行示例
# ============================================================

def main():
    print("=" * 60)
    print("Tree of Thoughts 会议安排工具")
    print("=" * 60)
    
    # 定义会议室
    rooms = [
        Room("R001", "大会议室", capacity=30),
        Room("R002", "中会议室A", capacity=15),
        Room("R003", "中会议室B", capacity=12),
        Room("R004", "小会议室", capacity=6),
    ]
    
    # 定义需要安排的会议
    meetings = [
        Meeting("M001", "产品评审会", duration=1, attendees=8),
        Meeting("M002", "技术分享会", duration=2, attendees=25),
        Meeting("M003", "需求讨论会", duration=1, attendees=5),
        Meeting("M004", "周会", duration=1, attendees=12),
        Meeting("M005", "客户沟通会", duration=1, attendees=4),
        Meeting("M006", "项目启动会", duration=2, attendees=10),
    ]
    
    # 打印输入信息
    print("\n📋 会议室列表:")
    for room in rooms:
        print(f"   {room.name} (容量: {room.capacity}人)")
    
    print("\n📋 会议列表:")
    for meeting in meetings:
        print(f"   {meeting.name} ({meeting.attendees}人, {meeting.duration}小时)")
    
    print(f"\n🕐 可用时间段: 9:00-17:00 (共9个时段)")
    
    # 创建 ToT 安排器
    scheduler = ToTMeetingScheduler(beam_width=3)
    
    print(f"\n🚀 开始使用 ToT 算法安排会议...")
    print(f"   beam_width = {scheduler.beam_width} (每步保留3个最佳方案)")
    print("")
    
    # 求解
    solution = scheduler.solve(meetings, rooms)
    
    # 打印结果
    scheduler.print_schedule(solution, meetings, rooms)
    
    print("\n" + "=" * 60)
    print("ToT 算法统计:")
    print(f"   探索节点数: {scheduler.nodes_explored}")
    print(f"   最终评分: {scheduler.best_score:.2f}")
    print("=" * 60)
    
    return solution

if __name__ == "__main__":
    main()