import threading

class Node:
    """Doubly Linked List node representing an item in the L1 cache."""
    def __init__(self, key=None, value=None):
        self.key = key
        self.value = value
        self.prev = None
        self.next = None

class LRUCache:
    """Custom LRU cache implemented from scratch using a Hash Map and a Doubly Linked List."""
    def __init__(self, capacity: int = 100):
        self.capacity = capacity
        self.cache_map = {}
        
        # Dummy head and tail to simplify list operations
        self.head = Node()
        self.tail = Node()
        self.head.next = self.tail
        self.tail.prev = self.head
        
        self.lock = threading.Lock()
        self.l1_evictions = 0

    def get(self, key: str):
        """Retrieve key's value. If hit, move node to head (MRU) and return value, else return None."""
        with self.lock:
            node = self.cache_map.get(key)
            if node is None:
                return None
            
            # Hit: Move to head
            self._remove(node)
            self._add_to_head(node)
            return node.value

    def put(self, key: str, value: str):
        """Insert or update a key-value pair. If capacity is exceeded, evicts the tail node."""
        with self.lock:
            node = self.cache_map.get(key)
            if node is not None:
                # Key exists: update value and move to head
                node.value = value
                self._remove(node)
                self._add_to_head(node)
            else:
                # Key is new: create node and insert at head
                new_node = Node(key, value)
                self.cache_map[key] = new_node
                self._add_to_head(new_node)
                
                # Check capacity and evict if necessary
                if len(self.cache_map) > self.capacity:
                    evict_node = self.tail.prev
                    self._remove(evict_node)
                    if evict_node.key in self.cache_map:
                        del self.cache_map[evict_node.key]
                    self.l1_evictions += 1

    def _remove(self, node: Node):
        """Remove node from current position in the Doubly Linked List."""
        prev_node = node.prev
        next_node = node.next
        prev_node.next = next_node
        next_node.prev = prev_node

    def _add_to_head(self, node: Node):
        """Insert node immediately after dummy head (making it the most recently used)."""
        first_node = self.head.next
        self.head.next = node
        node.prev = self.head
        node.next = first_node
        first_node.prev = node
