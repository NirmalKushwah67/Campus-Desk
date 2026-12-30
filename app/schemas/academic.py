from pydantic import BaseModel, ConfigDict, EmailStr, Field


class DepartmentCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    code: str = Field(..., min_length=2, max_length=20)


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    code: str | None = Field(default=None, min_length=2, max_length=20)


class DepartmentResponse(BaseModel):
    id: int
    name: str
    code: str

    model_config = ConfigDict(from_attributes=True)


class TeacherCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(default="teacher123", min_length=6, max_length=128)
    department_id: int | None = None
    designation: str = Field(default="Lecturer", min_length=2, max_length=100)
    qualification: str | None = Field(default=None, max_length=150)
    office_room: str | None = Field(default=None, max_length=50)
    bio: str | None = Field(default=None, max_length=500)


class TeacherUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: EmailStr | None = None
    department_id: int | None = None
    designation: str | None = Field(default=None, min_length=2, max_length=100)
    qualification: str | None = Field(default=None, max_length=150)
    office_room: str | None = Field(default=None, max_length=50)
    bio: str | None = Field(default=None, max_length=500)


class TeacherResponse(BaseModel):
    id: int
    full_name: str
    email: EmailStr
    department_id: int | None = None
    department_name: str | None = None
    designation: str
    qualification: str | None = None
    office_room: str | None = None
    bio: str | None = None


class CourseCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=150)
    code: str = Field(..., min_length=2, max_length=30)
    description: str | None = Field(default=None, max_length=500)
    semester: int = Field(default=1, ge=1, le=12)
    credits: int = Field(default=3, ge=1, le=10)
    department_id: int | None = None
    teacher_id: int | None = None


class CourseUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=150)
    code: str | None = Field(default=None, min_length=2, max_length=30)
    description: str | None = Field(default=None, max_length=500)
    semester: int | None = Field(default=None, ge=1, le=12)
    credits: int | None = Field(default=None, ge=1, le=10)
    department_id: int | None = None
    teacher_id: int | None = None


class CourseResponse(BaseModel):
    id: int
    title: str
    code: str
    description: str | None = None
    semester: int
    credits: int
    department_id: int | None = None
    department_name: str | None = None
    teacher_id: int | None = None
    teacher_name: str | None = None
