import asyncio
import sys
sys.path.insert(0, '.')
from direct_api_transport import DirectAPITransport

async def test_queue():
    transport = DirectAPITransport()
    await transport.connect()
    
    # Simulate what write() does for initialize
    control_request = {
        "type": "control_request",
        "request_id": "test_123",
        "request": {"subtype": "initialize"}
    }
    
    print("Putting control response in queue...")
    control_response = {
        "type": "control_response",
        "response": {
            "subtype": "success",
            "request_id": "test_123",
            "response": {"supported_commands": []}
        }
    }
    transport._message_queue.put_nowait(control_response)
    print(f"Queue size after put: {transport._message_queue.qsize()}")
    
    # Try to read from queue
    print("Reading from queue...")
    async for msg in transport.read_messages():
        print(f"Got message: {msg}")
        break
    
    await transport.close()
    print("Test complete!")

if __name__ == "__main__":
    asyncio.run(test_queue())
