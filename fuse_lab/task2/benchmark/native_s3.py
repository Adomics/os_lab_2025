import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from .base import Storage

class NativeS3(Storage):
    def __init__(self,endpoint,bucket):
        self.client=boto3.client('s3',endpoint_url=endpoint,region_name='us-east-1',
                                 config=Config(s3={'addressing_style':'path'},connect_timeout=5,read_timeout=60))
        self.bucket=bucket
    def ensure_bucket(self):
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError as e:
            if e.response['Error']['Code'] not in ('404','NoSuchBucket','NotFound'):
                raise
            self.client.create_bucket(Bucket=self.bucket)
    def put(self,key,data):
        self.client.put_object(Bucket=self.bucket,Key=key,Body=data)
    def get(self,key,offset=None,size=None):
        kw={} if offset is None else {'Range':f'bytes={offset}-{offset+size-1}'}
        body=self.client.get_object(Bucket=self.bucket,Key=key,**kw)['Body']
        try:
            return body.read()
        finally:
            body.close()
    def stat(self,key):
        return self.client.head_object(Bucket=self.bucket,Key=key)['ContentLength']
    def delete(self,key):
        self.client.delete_object(Bucket=self.bucket,Key=key)
